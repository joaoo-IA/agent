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
