"""Testes rigorosos da Missao de Recuperacao Estrutural (A01-A25)."""

from __future__ import annotations

import asyncio
from pathlib import Path

from google.adk.models.llm_response import LlmResponse
from google.genai import types as genai_types

from alpha_design_agent.tools import (
    check_static_frontend_compatibility,
    inspect_page_with_playwright,
    reset_browser_limits,
    start_local_preview,
    stop_local_preview,
    verify_delivery_claims_callback,
)


def test_a05_a06_a07_static_compatibility_tailwind_vite_and_valid(tmp_path: Path, monkeypatch) -> None:
    """A05-A07: Detecta Tailwind nao compilado e shell Vite, mas aprova estatico valido."""
    # A05: Cenario Vertice (Tailwind @tailwind sem CDN)
    vertice = tmp_path / "vertice"
    vertice.mkdir()
    (vertice / "index.html").write_text("<html><head><link rel='stylesheet' href='styles.css'></head><body><div class='hidden flex'>Menu</div></body></html>", encoding="utf-8")
    (vertice / "styles.css").write_text("@tailwind base;\n@tailwind utilities;", encoding="utf-8")
    c_vertice = check_static_frontend_compatibility(vertice)
    assert c_vertice["compatible"] is False
    assert any("@tailwind" in i for i in c_vertice["issues"])

    monkeypatch.setenv("ALPHA_WRITE_ROOT", str(vertice))
    prev = start_local_preview(port=8130)
    assert prev["status"] == "error"
    assert prev["error_code"] == "incompatible_static_build"

    # A07: Shell React/Vite sem build
    vite = tmp_path / "vite_shell"
    vite.mkdir()
    (vite / "index.html").write_text("<html><body><div id='root'></div><script type='module' src='/src/main.jsx'></script></body></html>", encoding="utf-8")
    c_vite = check_static_frontend_compatibility(vite)
    assert c_vite["compatible"] is False
    assert any("React/Vite" in i for i in c_vite["issues"])

    # A06: Projeto estatico valido nao e bloqueado
    valid = tmp_path / "valid_static"
    valid.mkdir()
    (valid / "index.html").write_text("<html><head><link rel='stylesheet' href='styles.css'></head><body><h1>Studio</h1></body></html>", encoding="utf-8")
    (valid / "styles.css").write_text("body { margin: 0; }", encoding="utf-8")
    assert check_static_frontend_compatibility(valid)["compatible"] is True


def test_a10_overflow_hidden_masking_detected_by_playwright(tmp_path: Path, monkeypatch) -> None:
    """A10: overflow-x: hidden mascarando conteudo cortado nao recebe aprovacao."""
    reset_browser_limits()
    (tmp_path / "index.html").write_text(
        "<!doctype html><html><head><style>html,body{overflow-x:hidden;margin:0;}"
        ".wide{width:2400px;height:40px;background:#333;}</style></head>"
        "<body><div class='wide'>Conteudo cortado</div></body></html>",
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
    finally:
        stop_local_preview()
        reset_browser_limits()


def test_a15_a16_a17_verifier_blocks_hallucinated_files_and_whatsapp_allows_prototype(tmp_path: Path, monkeypatch) -> None:
    """A15-A17: Bloqueia alucinacao de Navbar.jsx e envio WhatsApp real; permite prototipo simulado."""
    (tmp_path / "index.html").write_text("<html><body>Demo</body></html>", encoding="utf-8")
    monkeypatch.setenv("ALPHA_WRITE_ROOT", str(tmp_path))

    class Ctx:
        state = {"investigation_state": {"status": "CONCLUIDO"}}

    ctx = Ctx()
    # A15: Cita Navbar.jsx inexistente em ALPHA_WRITE_ROOT
    resp_wrong_proj = LlmResponse(
        content=genai_types.Content(role="model", parts=[genai_types.Part(text="Corrigi o componente Navbar.jsx.")])
    )
    blocked_proj = verify_delivery_claims_callback(ctx, resp_wrong_proj)
    assert blocked_proj is not None
    assert "BLOQUEIO DE IDENTIDADE DE PROJETO" in blocked_proj.content.parts[0].text

    # A16: Afirma envio pelo WhatsApp sem marcador de simulacao
    resp_whatsapp = LlmResponse(
        content=genai_types.Content(role="model", parts=[genai_types.Part(text="Agendamento enviado pelo WhatsApp com sucesso.")])
    )
    blocked_wa = verify_delivery_claims_callback(ctx, resp_whatsapp)
    assert blocked_wa is not None
    assert "BLOQUEIO DO VERIFICADOR" in blocked_wa.content.parts[0].text

    # A17: Prototipo explicitamente simulado e permitido
    resp_proto = LlmResponse(
        content=genai_types.Content(role="model", parts=[genai_types.Part(text="Prototipo simulado: demonstracao de envio pelo WhatsApp.")])
    )
    assert verify_delivery_claims_callback(ctx, resp_proto) is None
