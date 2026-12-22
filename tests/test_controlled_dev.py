"""Testes offline para edicao controlada, rollback, autocorrecao e preview local."""

from __future__ import annotations

import urllib.request
from pathlib import Path

from alpha_design_agent.tools import (
    reset_write_state,
    rollback_frontend_changes,
    start_local_preview,
    stop_local_preview,
    write_frontend_file,
)


def test_write_blocked_without_alpha_write_root(monkeypatch) -> None:
    reset_write_state()
    monkeypatch.delenv("ALPHA_WRITE_ROOT", raising=False)
    res = write_frontend_file("index.html", "<h1>x</h1>")
    assert res["status"] == "error"
    assert "ALPHA_WRITE_ROOT" in res["message"]


def test_write_blocks_traversal_env_and_disallowed_extensions(tmp_path: Path, monkeypatch) -> None:
    reset_write_state()
    monkeypatch.setenv("ALPHA_WRITE_ROOT", str(tmp_path))

    assert write_frontend_file("../outside.html", "<h1>x</h1>")["status"] == "error"
    assert write_frontend_file(".env", "SECRET=1")["status"] == "error"
    assert write_frontend_file("script.py", "print(1)")["status"] == "error"


def test_write_diff_rollback_and_self_correction_limit(tmp_path: Path, monkeypatch) -> None:
    reset_write_state()
    monkeypatch.setenv("ALPHA_WRITE_ROOT", str(tmp_path))
    target = tmp_path / "index.html"
    target.write_text("<h1>Original</h1>", encoding="utf-8")

    class Ctx:
        invocation_id = "inv-dev-1"

    ctx = Ctx()
    res1 = write_frontend_file("index.html", "<h1>V1</h1>", tool_context=ctx)
    assert res1["status"] == "success"
    assert "-<h1>Original</h1>" in res1["diff"]
    assert "+<h1>V1</h1>" in res1["diff"]

    # Autocorrecao: ate 2 tentativas permitidas, 3a bloqueada
    sc1 = write_frontend_file("index.html", "<h1>V2</h1>", is_self_correction=True, tool_context=ctx)
    sc2 = write_frontend_file("index.html", "<h1>V3</h1>", is_self_correction=True, tool_context=ctx)
    sc3 = write_frontend_file("index.html", "<h1>V4</h1>", is_self_correction=True, tool_context=ctx)
    assert sc1["status"] == "success"
    assert sc2["status"] == "success"
    assert sc3["status"] == "error"
    assert target.read_text(encoding="utf-8") == "<h1>V3</h1>"

    # Rollback restaura exatamente o original
    rb = rollback_frontend_changes(tool_context=ctx)
    assert rb["status"] == "success"
    assert target.read_text(encoding="utf-8") == "<h1>Original</h1>"
    reset_write_state()


def test_local_preview_port_restriction_and_lifecycle(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("ALPHA_WRITE_ROOT", str(tmp_path))
    (tmp_path / "index.html").write_text("<h1>Preview OK</h1>", encoding="utf-8")

    bad_port = start_local_preview(port=80)
    assert bad_port["status"] == "error"

    started = start_local_preview(port=8125)
    assert started["status"] == "success"
    assert started["url"] == "http://127.0.0.1:8125/"

    try:
        with urllib.request.urlopen(started["url"], timeout=3) as resp:
            body = resp.read().decode("utf-8")
        assert "Preview OK" in body
    finally:
        stopped = stop_local_preview()
        assert stopped["status"] == "success"


def test_playwright_detects_blank_page_and_js_error(tmp_path: Path, monkeypatch) -> None:
    """Reproduz pagina em branco + erro JS via preview local + Playwright (sem Gemini)."""
    import asyncio
    from alpha_design_agent.tools import (
        inspect_page_with_playwright,
        list_writable_files,
        read_writable_file,
        reset_browser_limits,
    )

    reset_browser_limits()
    reset_write_state()
    monkeypatch.setenv("ALPHA_WRITE_ROOT", str(tmp_path))

    # 1. Pagina em branco com erro JS
    write_frontend_file(
        "index.html",
        "<!doctype html><html><body><script>throw new Error('boom');</script></body></html>",
    )
    listed = list_writable_files()
    assert listed["status"] == "success"
    assert "index.html" in listed["files"]
    assert read_writable_file("index.html")["status"] == "success"

    started = start_local_preview(port=8126)
    assert started["status"] == "success"
    try:
        broken = asyncio.run(
            inspect_page_with_playwright(started["url"], viewport="desktop", take_screenshot=False)
        )
        assert broken["status"] == "render_error"
        assert broken["render_healthy"] is False
        assert any("Pagina em branco" in issue for issue in broken["render_issues"])
        assert any("boom" in err for err in broken["page_errors"])

        # 2. Correcao restaura render_healthy = True
        write_frontend_file(
            "index.html",
            "<!doctype html><html><body><h1>Demo Saudavel</h1></body></html>",
        )
        healthy = asyncio.run(
            inspect_page_with_playwright(started["url"], viewport="desktop", take_screenshot=False)
        )
        assert healthy["status"] == "success"
        assert healthy["render_healthy"] is True
        assert healthy["render_issues"] == []
    finally:
        stop_local_preview()
        reset_browser_limits()
        reset_write_state()


def test_full_deterministic_cycle_before_after_screenshots_and_rollback(tmp_path: Path, monkeypatch) -> None:
    """Ciclo completo deterministico em fixture isolada: leitura, edicao, preview, antes/depois e rollback."""
    import asyncio
    from alpha_design_agent.tools import (
        inspect_page_with_playwright,
        list_writable_files,
        reset_browser_limits,
    )

    demo_dir = tmp_path / "demo_isolated"
    demo_dir.mkdir()
    (demo_dir / "index.html").write_text(
        "<!doctype html><html><head><link rel='stylesheet' href='styles.css'></head>"
        "<body><main class='hero'><h1>Studio Demo</h1><p>Agendamento simples.</p></main></body></html>",
        encoding="utf-8",
    )
    css_orig = ":root { --bg: #f6f4ef; --ink: #1e1f1c; }\nbody { background: var(--bg); color: var(--ink); }\n"
    (demo_dir / "styles.css").write_text(css_orig, encoding="utf-8")

    reset_browser_limits()
    reset_write_state()
    monkeypatch.setenv("ALPHA_WRITE_ROOT", str(demo_dir))

    # Isolamento: list_writable_files deve ler demo_frontend
    struct = list_writable_files()
    assert struct["status"] == "success"
    assert "index.html" in struct["files"]

    started = start_local_preview(port=8128)
    assert started["status"] == "success"
    try:
        before = asyncio.run(
            inspect_page_with_playwright(started["url"], viewport="desktop", take_screenshot=True)
        )
        assert before["status"] == "success"
        assert before["render_healthy"] is True
        before_path = Path(before["screenshot_path"])
        assert before_path.is_file() and before_path.stat().st_size >= 5000

        css_orig = (demo_dir / "styles.css").read_text(encoding="utf-8")
        css_new = css_orig.replace("--bg: #f6f4ef;", "--bg: #1e293b;").replace("--ink: #1e1f1c;", "--ink: #f8fafc;")
        assert css_new != css_orig
        edited = write_frontend_file("styles.css", css_new)
        assert edited["status"] == "success"

        html_orig = (demo_dir / "index.html").read_text(encoding="utf-8")
        html_new = html_orig.replace("Agendamento simples para studios independentes", "Studio Demo — Tema Escuro Ativo")
        assert write_frontend_file("index.html", html_new)["status"] == "success"

        after = asyncio.run(
            inspect_page_with_playwright(started["url"], viewport="desktop", take_screenshot=True)
        )
        assert after["status"] == "success"
        assert after["render_healthy"] is True
        after_path = Path(after["screenshot_path"])
        assert after_path.is_file() and after_path.stat().st_size >= 5000

        # Nomes exclusivos e bytes distintos
        assert before_path != after_path
        assert before_path.read_bytes() != after_path.read_bytes()

        rb = rollback_frontend_changes()
        assert rb["status"] == "success"
        assert (demo_dir / "styles.css").read_text(encoding="utf-8") == css_orig
    finally:
        stop_local_preview()
        reset_browser_limits()
        reset_write_state()
