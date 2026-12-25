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
    assert len(root_agent.tools) == 18


def test_uiux_checklist_tool() -> None:
    for area in (
        "visual",
        "usabilidade",
        "responsividade",
        "acessibilidade",
        "estados",
        "consistencia",
    ):
        ok = get_uiux_audit_checklist(area)
        assert ok["status"] == "success"
        assert ok["focus_area"] == area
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


def test_visual_reliability_artifact_failure_and_guardrail() -> None:
    """Valida reporte de falha de artefato, bloqueio sem evidencia e limpeza de estado."""
    from pathlib import Path
    from google.adk.models.llm_response import LlmResponse
    from alpha_design_agent.tools import verify_visual_evidence_callback

    reset_vision_limits()
    sample = Path("artifacts/screenshots/_test_sample.png")
    sample.parent.mkdir(parents=True, exist_ok=True)
    if not sample.exists():
        sample.write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * 32)

    class FailingArtifactCtx:
        def __init__(self, invocation_id: str = "inv-1") -> None:
            self.state: dict = {}
            self.invocation_id = invocation_id

        async def save_artifact(self, filename: str, artifact: object) -> None:
            raise RuntimeError("ArtifactService indisponivel")

    ctx = FailingArtifactCtx("inv-1")
    res = asyncio.run(analyze_screenshot([str(sample)], tool_context=ctx))
    assert res["status"] == "success"
    assert res["queued_for_gemini"] is True
    assert res["artifacts_saved_count"] == 0
    assert res["images_loaded"][0]["artifact_saved"] is False
    assert "ArtifactService indisponivel" in res["artifact_errors"][0]

    # 1. Sem injecao efetiva, afirmacao visual deve ser bloqueada (substituida)
    resp_unverified = LlmResponse(
        content=genai_types.Content(
            role="model",
            parts=[genai_types.Part(text="Na screenshot, o contraste esta adequado.")],
        )
    )
    blocked = verify_visual_evidence_callback(ctx, resp_unverified)
    assert blocked is not None
    assert "BLOQUEIO DE CONFIABILIDADE VISUAL" in blocked.content.parts[0].text

    # 2. Analise legitima de codigo/DOM sem afirmacao visual (mesmo citando ausencia de screenshot) nao e bloqueada
    resp_code_only = LlmResponse(
        content=genai_types.Content(
            role="model",
            parts=[
                genai_types.Part(
                    text="Analise estatica somente codigo (sem screenshot): em Hero.jsx ha duas tags img eager. Hipotese visual: contraste do scrim depende da foto."
                )
            ],
        )
    )
    assert verify_visual_evidence_callback(ctx, resp_code_only) is None

    # 2b. Adversarial: declaracao de ausencia de screenshot + afirmacao visual inventada na mesma resposta
    resp_adversarial = LlmResponse(
        content=genai_types.Content(
            role="model",
            parts=[
                genai_types.Part(
                    text="Analise estatica sem screenshot. Na imagem, o botao principal esta verde com otima legibilidade."
                )
            ],
        )
    )
    blocked_adv = verify_visual_evidence_callback(ctx, resp_adversarial)
    assert blocked_adv is not None
    assert "BLOQUEIO DE CONFIABILIDADE VISUAL" in blocked_adv.content.parts[0].text

    # 3. Com injecao efetiva, evidencia persiste em multiplas chamadas da mesma tarefa
    req = LlmRequest(contents=[genai_types.Content(role="user", parts=[genai_types.Part(text="ok")])])
    inject_pending_images_callback(ctx, req)
    assert ctx.state["injected_visual_images"] == {
        "invocation_id": "inv-1",
        "files": [sample.name],
    }
    assert verify_visual_evidence_callback(ctx, resp_unverified) is None
    assert verify_visual_evidence_callback(ctx, resp_unverified) is None

    # 4. Isolamento entre tarefas (outro invocation_id nao herda evidencia)
    ctx.invocation_id = "inv-2"
    blocked_next_task = verify_visual_evidence_callback(ctx, resp_unverified)
    assert blocked_next_task is not None
    assert "BLOQUEIO DE CONFIABILIDADE VISUAL" in blocked_next_task.content.parts[0].text

    # 5. Falha de injecao (arquivo inexistente na fila) bloqueia resposta mesmo sem palavras-chave
    ctx_fail = FailingArtifactCtx("inv-fail")
    ctx_fail.state["pending_visual_images"] = [
        {"path": "artifacts/screenshots/nao_existe.png", "mime_type": "image/png"}
    ]
    inject_pending_images_callback(ctx_fail, req)
    blocked_inj_fail = verify_visual_evidence_callback(ctx_fail, resp_code_only)
    assert blocked_inj_fail is not None
    assert "BLOQUEIO DE CONFIABILIDADE VISUAL" in blocked_inj_fail.content.parts[0].text

    # 6. Isolamento entre sessoes
    ctx_other_session = FailingArtifactCtx("inv-1")
    assert verify_visual_evidence_callback(ctx_other_session, resp_unverified) is not None
    reset_vision_limits()


def test_load_skill_auditoria_frontend_and_security() -> None:
    """Valida carregamento sob demanda da skill e bloqueio de nomes invalidos."""
    from alpha_design_agent.tools import load_skill

    ok = load_skill("auditoria-frontend")
    assert ok["status"] == "success"
    assert "Direção de Arte" in ok["instructions"]
    assert "examples" not in ok

    with_examples = load_skill("auditoria-frontend", include_examples=True)
    assert with_examples["status"] == "success"
    assert "Falso Positivo Evitado" in with_examples["examples"]

    blocked = load_skill("../.env")
    assert blocked["status"] == "error"


def test_auto_skill_activation_selective_and_no_duplicates() -> None:
    """Valida ativacao automatica, nao ativacao em tarefa irrelevante e sem duplicacao."""
    from alpha_design_agent.tools import inject_skill_context_callback

    class Ctx:
        def __init__(self, invocation_id: str) -> None:
            self.state: dict = {}
            self.invocation_id = invocation_id

    # 1. Tarefa irrelevante nao ativa a skill
    ctx_irrelevant = Ctx("inv-irrelevant")
    req_irrelevant = LlmRequest(
        contents=[genai_types.Content(role="user", parts=[genai_types.Part(text="Qual a capital da Franca?")])]
    )
    inject_skill_context_callback(ctx_irrelevant, req_irrelevant)
    assert len(req_irrelevant.contents) == 1
    assert "loaded_skills" not in ctx_irrelevant.state

    # 2. Auditoria frontend ativa automaticamente e nao duplica na mesma tarefa
    ctx_audit = Ctx("inv-audit-1")
    req_audit = LlmRequest(
        contents=[genai_types.Content(role="user", parts=[genai_types.Part(text="Faca uma auditoria completa da Hero")])]
    )
    inject_skill_context_callback(ctx_audit, req_audit)
    assert len(req_audit.contents) == 2
    assert "SKILL ATIVA: auditoria-frontend" in req_audit.contents[-1].parts[0].text

    # Segunda chamada na mesma tarefa nao duplica
    inject_skill_context_callback(ctx_audit, req_audit)
    assert len(req_audit.contents) == 2

    # 3. Nova tarefa (novo invocation_id) ativa novamente quando aplicavel (ex.: uso de ferramenta frontend)
    ctx_audit.invocation_id = "inv-audit-2"
    req_tool = LlmRequest(
        contents=[
            genai_types.Content(
                role="model",
                parts=[genai_types.Part(function_call=genai_types.FunctionCall(name="read_project_file", args={}))],
            )
        ]
    )
    inject_skill_context_callback(ctx_audit, req_tool)
    assert len(req_tool.contents) == 2

    # 4. Chamada subsequente a load_skill na mesma tarefa nao duplica o SKILL.md
    from alpha_design_agent.tools import load_skill

    dedup = load_skill("auditoria-frontend", tool_context=ctx_audit)
    assert dedup["status"] == "success"
    assert dedup.get("already_active") is True
    assert "instructions" not in dedup


def test_load_knowledge_allowlist_dedup_and_limit() -> None:
    """Valida allowlist, deduplicacao e limite de 2 modulos por tarefa em load_knowledge."""
    from alpha_design_agent.tools import load_knowledge

    class Ctx:
        def __init__(self, invocation_id: str) -> None:
            self.state: dict = {}
            self.invocation_id = invocation_id

    ctx = Ctx("inv-k1")
    ok = load_knowledge(["direcao-arte-composicao"], tool_context=ctx)
    assert ok["status"] == "success"
    assert "direcao-arte-composicao" in ok["modules"]

    # Duplicado e ignorado sem erro
    dup = load_knowledge(["direcao-arte-composicao", "engenharia-frontend"], tool_context=ctx)
    assert dup["status"] == "success"
    assert "direcao-arte-composicao" in dup["skipped_duplicates"]
    assert "engenharia-frontend" in dup["modules"]

    # Terceiro modulo na mesma tarefa excede o limite de 2
    over = load_knowledge(["ux-estrategica-interacao"], tool_context=ctx)
    assert over["status"] == "error"

    # Topico fora da allowlist e bloqueado
    bad = load_knowledge(["../.env"], tool_context=ctx)
    assert bad["status"] == "error"
