"""Testes unitarios (simulados) e de integracao real para o Alpha Design Agent."""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import AsyncGenerator
from unittest.mock import patch

import pytest
from google.adk.models.llm_request import LlmRequest
from google.adk.models.llm_response import LlmResponse
from google.adk.runners import InMemoryRunner
from google.adk.sessions.state import State
from google.genai import types as genai_types

from alpha_design_agent import root_agent
from alpha_design_agent.agent import get_uiux_audit_checklist
from alpha_design_agent.config import AgentSettings, resolve_model
from alpha_design_agent.resilience import AllModelsUnavailableError, ResilientGeminiLlm
from alpha_design_agent.tools import (
    analyze_screenshot,
    inject_pending_images_callback,
    inspect_page_with_playwright,
    reset_search_state,
    reset_vision_limits,
    search_web_references,
)


def test_default_model_resolution() -> None:
    settings = AgentSettings(
        model_provider="gemini",
        model_id="gemini-3.5-flash-lite",
        fallback_models=["gemini-3.1-flash-lite"],
    )
    resolved = resolve_model(settings)
    assert isinstance(resolved, ResilientGeminiLlm)
    assert resolved.model == "gemini-3.5-flash-lite"
    assert resolved.fallback_models == ["gemini-3.1-flash-lite"]


def test_invalid_provider_raises() -> None:
    settings = AgentSettings(model_provider="unknown", model_id="any")
    with pytest.raises(ValueError, match="Provedor de modelo nao suportado"):
        resolve_model(settings)


def test_root_agent_configuration() -> None:
    assert root_agent.name == "alpha_design_agent"
    assert isinstance(root_agent.model, ResilientGeminiLlm)
    assert root_agent.before_model_callback is not None
    assert len(root_agent.tools) == 8


def test_uiux_checklist_tool() -> None:
    ok = get_uiux_audit_checklist("visual")
    assert ok["status"] == "success"
    assert len(ok["items"]) >= 3

    err = get_uiux_audit_checklist("inexistente")
    assert err["status"] == "error"


def test_inmemory_runner_instantiation() -> None:
    runner = InMemoryRunner(agent=root_agent)
    assert runner.agent.name == "alpha_design_agent"


def test_simulated_503_recovery_and_fallback() -> None:
    """Simula erro 503 no modelo principal e valida fallback para gemini-3.1-flash-lite."""
    llm = ResilientGeminiLlm(
        model="gemini-3.5-flash-lite",
        fallback_models=["gemini-3.1-flash-lite"],
        max_attempts_per_model=2,
        initial_delay_seconds=0.01,
        jitter_seconds=0.0,
    )
    req = LlmRequest(contents=[genai_types.Content(role="user", parts=[genai_types.Part(text="oi")])])

    class FakeClient:
        def __init__(self, model_id: str) -> None:
            self.model_id = model_id

        async def generate_content_async(
            self, llm_request: LlmRequest, stream: bool = False
        ) -> AsyncGenerator[LlmResponse, None]:
            if self.model_id == "gemini-3.5-flash-lite":
                raise RuntimeError("503 UNAVAILABLE: service overloaded")
            yield LlmResponse(
                content=genai_types.Content(
                    role="model", parts=[genai_types.Part(text=f"ok-from-{self.model_id}")]
                )
            )

    async def _run() -> list[LlmResponse]:
        with patch.object(llm, "_build_client", side_effect=lambda m: FakeClient(m)):
            return [resp async for resp in llm.generate_content_async(req)]

    outputs = asyncio.run(_run())
    assert len(outputs) == 1
    assert outputs[0].content.parts[0].text == "ok-from-gemini-3.1-flash-lite"


def test_simulated_all_models_unavailable() -> None:
    """Valida mensagem clara quando todos os modelos falham com 503."""
    llm = ResilientGeminiLlm(
        model="gemini-3.5-flash-lite",
        fallback_models=["gemini-3.1-flash-lite"],
        max_attempts_per_model=2,
        initial_delay_seconds=0.01,
        jitter_seconds=0.0,
    )
    req = LlmRequest(contents=[genai_types.Content(role="user", parts=[genai_types.Part(text="oi")])])

    class Always503Client:
        async def generate_content_async(
            self, llm_request: LlmRequest, stream: bool = False
        ) -> AsyncGenerator[LlmResponse, None]:
            raise RuntimeError("503 UNAVAILABLE")
            yield  # pragma: no cover

    async def _run() -> None:
        with patch.object(llm, "_build_client", return_value=Always503Client()):
            async for _ in llm.generate_content_async(req):
                pass

    with pytest.raises(AllModelsUnavailableError, match="Todos os modelos Gemini"):
        asyncio.run(_run())


@pytest.mark.integration
def test_real_web_search_ddgs() -> None:
    """Teste real de pesquisa na internet via DuckDuckGo (sem custo/API key)."""
    res = search_web_references("WCAG color contrast guidelines", max_results=2, validate_urls=True)
    assert res["status"] == "success"
    assert res["count"] >= 1
    assert res["results"][0]["url"].startswith("http")


@pytest.mark.integration
def test_real_playwright_navigation_and_screenshot() -> None:
    """Teste real de navegacao e captura de screenshot com Playwright."""
    res = asyncio.run(
        inspect_page_with_playwright(
            url="https://example.com",
            viewport="mobile",
            take_screenshot=True,
        )
    )
    assert res["status"] == "success"
    assert "Example Domain" in res["title"]
    assert res["screenshot_path"] is not None
    assert Path(res["screenshot_path"]).exists()


def test_analyze_screenshot_security_and_limits() -> None:
    """Valida restricao de diretorio e limite de chamadas em codigo."""
    reset_vision_limits()
    denied = asyncio.run(analyze_screenshot(["../.env"]))
    assert denied["status"] == "error"
    assert "Acesso negado" in denied["message"]

    reset_vision_limits()
    for _ in range(6):
        asyncio.run(analyze_screenshot([]))
    limited = asyncio.run(analyze_screenshot([]))
    assert limited["status"] == "error"
    assert "Limite" in limited["message"]
    reset_vision_limits()


def test_analyze_screenshot_multimodal_binary_injection() -> None:
    """Prova que bytes reais da imagem sao anexados ao LlmRequest via callback."""
    reset_vision_limits()
    screenshots_dir = Path("artifacts/screenshots")
    screenshots_dir.mkdir(parents=True, exist_ok=True)
    sample_png = screenshots_dir / "_test_sample.png"
    fake_png_bytes = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"
    sample_png.write_bytes(fake_png_bytes)

    class FakeCtx:
        def __init__(self) -> None:
            self.state = State(value={}, delta={})

        async def save_artifact(self, filename: str, artifact: object) -> None:
            return None

    ctx = FakeCtx()
    try:
        res = asyncio.run(analyze_screenshot([str(sample_png)], tool_context=ctx))
        assert res["status"] == "success"
        assert res["mode"] == "single"

        req = LlmRequest(
            contents=[genai_types.Content(role="user", parts=[genai_types.Part(text="analise")])]
        )
        inject_pending_images_callback(ctx, req)

        last_parts = req.contents[-1].parts
        image_parts = [p for p in last_parts if getattr(p, "inline_data", None) is not None]
        assert len(image_parts) == 1
        assert image_parts[0].inline_data.mime_type == "image/png"
        assert image_parts[0].inline_data.data == fake_png_bytes
        assert ctx.state.get("pending_visual_images") == []
    finally:
        sample_png.unlink(missing_ok=True)
        reset_vision_limits()


def test_search_deduplication_and_cache() -> None:
    """Valida deduplicacao de dominios e cache de consultas repetidas."""
    reset_search_state()
    fake_ddgs_results = [
        {"title": "A1", "href": "https://dribbble.com/shots/1", "body": "x"},
        {"title": "A2", "href": "https://www.dribbble.com/shots/2", "body": "y"},
        {"title": "B1", "href": "https://behance.net/gallery/1", "body": "z"},
    ]

    with patch("alpha_design_agent.tools.web_search.DDGS") as mock_ddgs:
        mock_ddgs.return_value.text.return_value = fake_ddgs_results
        first = search_web_references("saas dashboard ui", max_results=5, validate_urls=False)
        second = search_web_references("saas dashboard ui", max_results=5, validate_urls=False)

    assert first["status"] == "success"
    assert first["count"] == 2
    assert second.get("cached") is True
    assert mock_ddgs.return_value.text.call_count == 1
    reset_search_state()


@pytest.mark.integration
def test_real_playwright_capture_and_multimodal_forwarding() -> None:
    """Teste real: Playwright captura desktop+mobile e analyze_screenshot anexa ambos os PNGs."""
    reset_vision_limits()
    desktop = asyncio.run(
        inspect_page_with_playwright("https://example.com", viewport="desktop", take_screenshot=True)
    )
    mobile = asyncio.run(
        inspect_page_with_playwright("https://example.com", viewport="mobile", take_screenshot=True)
    )
    assert desktop["status"] == "success"
    assert mobile["status"] == "success"

    class FakeCtx:
        def __init__(self) -> None:
            self.state = State(value={}, delta={})

        async def save_artifact(self, filename: str, artifact: object) -> None:
            return None

    ctx = FakeCtx()
    res = asyncio.run(
        analyze_screenshot(
            [desktop["screenshot_path"], mobile["screenshot_path"]],
            analysis_focus="comparacao",
            tool_context=ctx,
        )
    )
    assert res["status"] == "success"
    assert res["mode"] == "comparison"
    assert len(res["images_loaded"]) == 2

    req = LlmRequest(
        contents=[genai_types.Content(role="user", parts=[genai_types.Part(text="compare")])]
    )
    inject_pending_images_callback(ctx, req)

    image_parts = [
        p for p in req.contents[-1].parts if getattr(p, "inline_data", None) is not None
    ]
    assert len(image_parts) == 2
    assert all(p.inline_data.mime_type == "image/png" and len(p.inline_data.data) > 1000 for p in image_parts)
    reset_vision_limits()
