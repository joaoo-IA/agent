"""Testes de regressao para confiabilidade investigativa (Frentes A-E)."""

from __future__ import annotations

from types import SimpleNamespace

from google.genai import types as genai_types

from alpha_design_agent.tools.research_registry import (
    RESEARCH_REQUIRED_KEY,
    RESEARCH_STATE_KEY,
    auto_register_page_access,
    auto_register_search_results,
    consume_session_quota,
    get_operational_summary,
    record_operation,
    verify_research_evidence_callback,
)


def _ctx(state: dict, inv_id: str = "inv-1") -> SimpleNamespace:
    return SimpleNamespace(state=state, invocation_id=inv_id)


def _resp(text: str) -> SimpleNamespace:
    return SimpleNamespace(content=genai_types.Content(parts=[genai_types.Part(text=text)]))


def test_1_found_in_search_not_accessed_flags_warning() -> None:
    state: dict = {}
    ctx = _ctx(state, "inv-1")
    auto_register_search_results([{"url": "https://example.com", "title": "Ex"}], ctx)
    out = verify_research_evidence_callback(ctx, _resp("Investigacao completa com 3 fontes."))
    assert out is not None
    assert "AVISO DE PESQUISA SEM EVIDÊNCIA" in out.content.parts[-1].text


def test_2_metric_without_accessed_evidence_flags_warning() -> None:
    state: dict = {}
    ctx = _ctx(state, "inv-2")
    out = verify_research_evidence_callback(
        ctx, _resp("Reducao de 40% no tempo e custo de US$ 10.000.")
    )
    assert out is not None
    assert "AVISO DE MÉTRICA SEM FONTE" in out.content.parts[-1].text


def test_3_incomplete_investigation_declared_complete_flags_contradiction() -> None:
    state: dict = {}
    ctx = _ctx(state, "inv-3")
    auto_register_search_results([{"url": "https://a.com", "title": "A"}], ctx)
    auto_register_page_access("https://a.com", "desktop", None, False, ctx)
    out = verify_research_evidence_callback(ctx, _resp("Investigacao completa e sucesso completo."))
    assert out is not None
    assert "AVISO" in out.content.parts[-1].text


def test_4_screenshot_name_distinct_from_ref_id() -> None:
    state: dict = {}
    ctx = _ctx(state, "inv-4")
    auto_register_page_access("https://fresha.com", "mobile", "artifacts/screenshots/fresha.png", True, ctx)
    summary = get_operational_summary(state, "inv-4")
    ref = summary["current_references"][0]
    assert ref["ref_id"] == "REF-01"
    assert ref["screenshot_path"] == "artifacts/screenshots/fresha.png"
    assert ref["ref_id"] != ref["screenshot_path"]


def test_5_missing_quotas_reported_as_indisponivel() -> None:
    summary = get_operational_summary({}, "inv-5")
    assert summary["quotas"]["search_used"] == "indisponivel"
    assert summary["quotas"]["browser_used"] == "indisponivel"


def test_6_historical_evidence_separated_from_current_task() -> None:
    state: dict = {}
    auto_register_page_access("https://old.com", "mobile", "old.png", True, _ctx(state, "inv-old"))
    auto_register_page_access("https://new.com", "mobile", "new.png", True, _ctx(state, "inv-new"))
    summary = get_operational_summary(state, "inv-new")
    assert len(summary["current_references"]) == 1
    assert summary["current_references"][0]["url"] == "https://new.com"
    assert len(summary["historical_references"]) == 1
    assert summary["historical_references"][0]["url"] == "https://old.com"


def test_7_new_session_isolated_quotas() -> None:
    s1 = _ctx({}, "inv-a")
    s2 = _ctx({}, "inv-b")
    ok1, used1, rem1 = consume_session_quota(s1, "quota_search_calls", 6, 1)
    ok2, used2, rem2 = consume_session_quota(s2, "quota_search_calls", 6, 1)
    assert (ok1, used1, rem1) == (True, 1, 5)
    assert (ok2, used2, rem2) == (True, 1, 5)


def test_8_http_failure_followed_by_recovery() -> None:
    state: dict = {}
    ctx = _ctx(state, "inv-8")
    auto_register_page_access("https://site.com/404", "desktop", None, False, ctx)
    auto_register_page_access("https://site.com/ok", "desktop", "ok.png", True, ctx)
    record_operation(ctx, "inspect_page_with_playwright", "render_error", "https://site.com/404")
    record_operation(ctx, "inspect_page_with_playwright", "success", "https://site.com/ok")
    summary = get_operational_summary(state, "inv-8")
    states = {r["url"]: r["state"] for r in summary["current_references"]}
    assert states["https://site.com/404"] == "access_failed"
    assert states["https://site.com/ok"] == "page_accessed"
    assert summary["operations_total"] == 2


def test_9_conceptual_task_without_research_passes_cleanly() -> None:
    state: dict = {}
    ctx = _ctx(state, "inv-9")
    assert RESEARCH_REQUIRED_KEY not in state
    out = verify_research_evidence_callback(
        ctx, _resp("Arquitetura conceitual baseada em principios de hierarquia visual.")
    )
    assert out is None
