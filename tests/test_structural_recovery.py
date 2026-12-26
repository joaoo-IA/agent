"""Testes rigorosos da Recuperacao Estrutural: contexto unico, estilos computados e ciclo fechado."""

from __future__ import annotations

import asyncio
from pathlib import Path

from google.adk.models.llm_response import LlmResponse
from google.genai import types as genai_types

from alpha_design_agent.tools import (
    check_static_frontend_compatibility,
    inspect_page_with_playwright,
    reset_browser_limits,
    reset_write_state,
    start_local_preview,
    stop_local_preview,
    verify_delivery_claims_callback,
    write_frontend_file,
)


def test_a05_a06_a07_static_compatibility_tailwind_vite_and_valid(tmp_path: Path, monkeypatch) -> None:
    """A05-A07: Detecta Tailwind nao compilado e shell Vite, mas aprova estatico valido."""
    vertice = tmp_path / "vertice"
    vertice.mkdir()
    (vertice / "index.html").write_text("<html><head><link rel='stylesheet' href='styles.css'></head><body><div class='hidden flex'>Menu</div></body></html>", encoding="utf-8")
    (vertice / "styles.css").write_text("@tailwind base;\n@tailwind utilities;", encoding="utf-8")
    c_vertice = check_static_frontend_compatibility(vertice)
    assert c_vertice["compatible"] is False

    monkeypatch.setenv("ALPHA_WRITE_ROOT", str(vertice))
    prev = start_local_preview(port=8130)
    assert prev["status"] == "error"
    assert prev["error_code"] == "incompatible_static_build"

    vite = tmp_path / "vite_shell"
    vite.mkdir()
    (vite / "index.html").write_text("<html><body><div id='root'></div><script type='module' src='/src/main.jsx'></script></body></html>", encoding="utf-8")
    assert check_static_frontend_compatibility(vite)["compatible"] is False

    valid = tmp_path / "valid_static"
    valid.mkdir()
    (valid / "index.html").write_text("<html><head><link rel='stylesheet' href='styles.css'></head><body><h1>Studio</h1></body></html>", encoding="utf-8")
    (valid / "styles.css").write_text("body { margin: 0; }", encoding="utf-8")
    assert check_static_frontend_compatibility(valid)["compatible"] is True


def test_a10_and_computed_hidden_style_detected_by_playwright(tmp_path: Path, monkeypatch) -> None:
    """A10 + estilos computados: detecta overflow-x: hidden e classe .hidden nao aplicada."""
    reset_browser_limits()
    (tmp_path / "index.html").write_text(
        "<!doctype html><html><head><style>html,body{overflow-x:hidden;margin:0;}"
        ".wide{width:2400px;height:40px;background:#333;}</style></head>"
        "<body><div class='wide'>Cortado</div><div class='hidden'>Menu oculto</div></body></html>",
        encoding="utf-8",
    )
    monkeypatch.setenv("ALPHA_WRITE_ROOT", str(tmp_path))
    started = start_local_preview(port=8131)
    assert started["status"] == "success"
    try:
        res = asyncio.run(inspect_page_with_playwright(started["url"], viewport="mobile", take_screenshot=False))
        assert res["status"] == "render_error"
        assert res["render_healthy"] is False
        assert any("overflow-x: hidden" in i for i in res["render_issues"])
        assert any(".hidden" in i for i in res["render_issues"])
    finally:
        stop_local_preview()
        reset_browser_limits()


def test_closed_loop_operation_verifier_invalidation_and_limit(tmp_path: Path, monkeypatch) -> None:
    """Escrita invalida validacao anterior; sem revalidacao dispara continuacao (max 2x) e depois bloqueia."""
    reset_write_state()
    reset_browser_limits()
    (tmp_path / "index.html").write_text("<html><body><h1>V1</h1></body></html>", encoding="utf-8")
    monkeypatch.setenv("ALPHA_WRITE_ROOT", str(tmp_path))

    class Ctx:
        def __init__(self) -> None:
            self.state: dict = {}
            self.invocation_id = "inv-dev-loop"

    ctx = Ctx()
    assert write_frontend_file("index.html", "<html><body><h1>V2</h1></body></html>", tool_context=ctx)["status"] == "success"
    assert ctx.state["active_project_context"]["last_write_seq"] == 1
    assert ctx.state["active_project_context"]["last_validated_seq"] == 0

    resp = LlmResponse(content=genai_types.Content(role="model", parts=[genai_types.Part(text="Concluido!")]))

    # Tentativas 1 e 2: dispara continuacao
    c1 = verify_delivery_claims_callback(ctx, resp)
    assert c1 is not None and "CONTINUACAO DE VERIFICACAO FRONTEND" in c1.content.parts[0].text
    c2 = verify_delivery_claims_callback(ctx, resp)
    assert c2 is not None and "CONTINUACAO DE VERIFICACAO FRONTEND" in c2.content.parts[0].text

    # Tentativa 3: bloqueia definitivamente
    b3 = verify_delivery_claims_callback(ctx, resp)
    assert b3 is not None and "BLOQUEIO DE VERIFICAÇÃO FRONTEND" in b3.content.parts[0].text

    reset_write_state()
    reset_browser_limits()
