"""Testes offline da Etapa 01: Inteligencia de Pesquisa, Rastreabilidade e SSRF."""

from __future__ import annotations

import asyncio
from unittest.mock import MagicMock, patch

from google.adk.models.llm_request import LlmRequest
from google.genai import types as genai_types

from alpha_design_agent.tools import (
    inject_skill_context_callback,
    inspect_page_with_playwright,
    is_safe_public_url,
    load_skill,
    record_research_reference,
    reset_browser_limits,
    reset_search_state,
    search_web_references,
)
from alpha_design_agent.tools.web_search import MAX_SEARCH_CALLS_PER_SESSION


def test_1_reference_found_not_accessed_cannot_claim_high_visual_confidence() -> None:
    """1. Referencia encontrada na busca, nao acessada, mantem estado 'found_in_search'."""
    class Ctx:
        state: dict = {}

    ctx = Ctx()
    res = record_research_reference(
        url="https://example.com/ref1",
        product_name="Ref 1",
        pattern_observed="Snippet de busca",
        relevance="Alta",
        principle="Clareza acima da dobra",
        application="Adaptar CTA",
        limitations="Nao acessada",
        confidence="alta",
        tool_context=ctx,
    )
    assert res["status"] == "success"
    assert res["reference"]["state"] == "found_in_search"
    assert res["reference"]["confidence"] == "media"


def test_2_skill_pesquisa_referencias_selective_and_no_duplicates() -> None:
    """2. Skill pesquisa-referencias ativa seletivamente e sem duplicacao."""
    ok = load_skill("pesquisa-referencias")
    assert ok["status"] == "success"
    assert "Orçamento Padrão de Pesquisa" in ok["instructions"]

    class Ctx:
        def __init__(self, inv: str) -> None:
            self.state: dict = {}
            self.invocation_id = inv

    ctx = Ctx("inv-res-1")
    req = LlmRequest(
        contents=[genai_types.Content(role="user", parts=[genai_types.Part(text="Pesquise concorrentes de barbearia")])]
    )
    inject_skill_context_callback(ctx, req)
    assert len(req.contents) == 2
    assert "SKILL ATIVA: pesquisa-referencias" in req.contents[-1].parts[0].text

    inject_skill_context_callback(ctx, req)
    assert len(req.contents) == 2


def test_3_and_4_search_deduplication_and_session_budget() -> None:
    """4 e 5. Deduplicacao por dominio/cache e respeito ao orcamento de pesquisa."""
    reset_search_state()
    fake_results = [
        {"title": "A1", "href": "https://www.sitea.com/p1", "body": "desc 1"},
        {"title": "A2", "href": "https://sitea.com/p2", "body": "desc 2"},
        {"title": "B1", "href": "https://siteb.com/p1", "body": "desc 3"},
    ]
    with patch("alpha_design_agent.tools.web_search.DDGS") as mock_ddgs:
        mock_ddgs.return_value.text.return_value = fake_results
        r1 = search_web_references("barbershop booking ui", validate_urls=False)
        assert r1["status"] == "success"
        assert r1["count"] == 2  # sitea.com deduplicado

        # Cache nao consome cota
        r1_cached = search_web_references("barbershop booking ui", validate_urls=False)
        assert r1_cached.get("cached") is True

        # Atinge limite global de sessao sem ampliar
        for i in range(MAX_SEARCH_CALLS_PER_SESSION):
            search_web_references(f"query {i}", validate_urls=False)
        over = search_web_references("query extra", validate_urls=False)
        assert over["status"] == "error"
    reset_search_state()


def test_5_ssrf_blocks_private_metadata_and_allows_authorized_preview() -> None:
    """7. Bloqueia localhost/redes privadas/metadata em pesquisa publica e preserva preview 8100-8199."""
    assert is_safe_public_url("http://169.254.169.254/latest/meta-data/")[0] is False
    assert is_safe_public_url("http://127.0.0.1:8080/admin")[0] is False
    assert is_safe_public_url("http://192.168.1.1/")[0] is False
    assert is_safe_public_url("http://localhost:3000/")[0] is False
    assert is_safe_public_url("https://example.com/")[0] is True

    # Preview local autorizado apenas em 8100-8199
    assert is_safe_public_url("http://127.0.0.1:8120/", allow_local_preview=True)[0] is True
    assert is_safe_public_url("http://127.0.0.1:9000/", allow_local_preview=True)[0] is False

    reset_browser_limits()
    blocked = asyncio.run(
        inspect_page_with_playwright("http://169.254.169.254/latest/meta-data/", take_screenshot=False)
    )
    assert blocked["status"] == "error"
    assert "SSRF" in blocked["message"]
    reset_browser_limits()


def test_6_natural_research_intent_and_auto_tracking() -> None:
    """Solicitacao natural ativa skill e auto_register rastreia busca -> acesso -> visual."""
    from alpha_design_agent.tools.research_registry import (
        auto_register_page_access,
        auto_register_search_results,
        mark_visual_analyzed_by_screenshots,
    )

    class Ctx:
        def __init__(self, inv: str) -> None:
            self.state: dict = {}
            self.invocation_id = inv

    ctx = Ctx("inv-nat-1")
    req = LlmRequest(
        contents=[genai_types.Content(role="user", parts=[genai_types.Part(text="Investigue melhores praticas de mercado para agendamento")])]
    )
    inject_skill_context_callback(ctx, req)
    assert len(req.contents) == 2
    assert "SKILL ATIVA: pesquisa-referencias" in req.contents[-1].parts[0].text

    auto_register_search_results([{"title": "Fresha", "url": "https://www.fresha.com/"}], ctx)
    assert ctx.state["research_references"]["https://www.fresha.com/"]["state"] == "found_in_search"

    auto_register_page_access("https://www.fresha.com/", "mobile", "artifacts/screenshots/fresha.png", True, ctx)
    assert ctx.state["research_references"]["https://www.fresha.com/"]["state"] == "page_accessed"

    mark_visual_analyzed_by_screenshots(["artifacts/screenshots/fresha.png"], ctx.state)
    assert ctx.state["research_references"]["https://www.fresha.com/"]["state"] == "visually_analyzed"


def test_7_research_verification_callback_metrics_and_honest_partial() -> None:
    """Bloqueia/avisa metrica sem fonte e pesquisa sem acesso, mas permite entrega parcial honesta."""
    from google.adk.models.llm_response import LlmResponse
    from alpha_design_agent.tools import verify_research_evidence_callback

    class Ctx:
        def __init__(self, inv: str) -> None:
            self.state: dict = {"research_required_invocation": inv, "research_references": {}}
            self.invocation_id = inv

    ctx = Ctx("inv-ver-1")
    resp_bad = LlmResponse(
        content=genai_types.Content(
            role="model",
            parts=[genai_types.Part(text="Estudos mostram aumento de 28% na conversao.")],
        )
    )
    checked = verify_research_evidence_callback(ctx, resp_bad)
    assert checked is not None
    txt = checked.content.parts[-1].text
    assert "BLOQUEIO DE PESQUISA INCOMPLETA" in txt

    # Com referencia acessada, metrica sem URL ainda recebe aviso
    ctx.state["research_references"] = {
        "https://example.com/a": {"invocation_id": "inv-ver-1", "state": "document_extracted"}
    }
    checked_metric = verify_research_evidence_callback(ctx, resp_bad)
    assert checked_metric is not None
    assert "AVISO DE MÉTRICA SEM FONTE" in checked_metric.content.parts[-1].text

    resp_honest = LlmResponse(
        content=genai_types.Content(
            role="model",
            parts=[genai_types.Part(text="Entrega parcial: nao foi possivel acessar os concorrentes. Hipotese: melhoria de 28%.")],
        )
    )
    assert verify_research_evidence_callback(ctx, resp_honest) is None


def test_8_session_quota_isolation_between_sessions() -> None:
    """Nova sessao nao herda cota gasta por sessao anterior."""
    reset_search_state()

    class SessionCtx:
        def __init__(self, inv: str) -> None:
            self.state: dict = {}
            self.invocation_id = inv

    ctx_a = SessionCtx("sess-a")
    ctx_b = SessionCtx("sess-b")

    with patch("alpha_design_agent.tools.web_search.DDGS") as mock_ddgs:
        mock_ddgs.return_value.text.return_value = [
            {"title": "Site", "href": "https://example.com/", "body": "ok"}
        ]
        # Sessao A esgota as 6 buscas
        for i in range(MAX_SEARCH_CALLS_PER_SESSION):
            res = search_web_references(f"sess a query {i}", validate_urls=False, tool_context=ctx_a)
            assert res["status"] == "success"
            assert res["quota_remaining"] == MAX_SEARCH_CALLS_PER_SESSION - (i + 1)

        over_a = search_web_references("sess a extra", validate_urls=False, tool_context=ctx_a)
        assert over_a["status"] == "error"

        # Sessao B comeca limpa com cota completa
        res_b = search_web_references("sess b query 1", validate_urls=False, tool_context=ctx_b)
        assert res_b["status"] == "success"
        assert res_b["quota_used"] == 1
        assert res_b["quota_remaining"] == MAX_SEARCH_CALLS_PER_SESSION - 1
    reset_search_state()
