"""Testes offline da Missao 02/04: estado investigativo, perfis mistos e recuperacao."""

from __future__ import annotations

from google.adk.models.llm_request import LlmRequest
from google.adk.models.llm_response import LlmResponse
from google.adk.tools.function_tool import FunctionTool
from google.genai import types as genai_types

from alpha_design_agent import root_agent
from alpha_design_agent.tools import (
    apply_tool_profile_callback,
    get_or_init_investigation,
    record_investigation_operation,
    transition_investigation_state,
    verify_research_evidence_callback,
)
from alpha_design_agent.tools.research_registry import auto_register_search_results


def test_1_investigation_state_transitions_and_isolation() -> None:
    """Estado investigativo e isolado por invocation_id e controla transicoes."""
    state: dict = {}
    inv1 = get_or_init_investigation(state, "inv-1", objective="Auditar Reserva")
    assert inv1["status"] == "RECEBIDO"

    class Ctx:
        def __init__(self, inv_id: str) -> None:
            self.state = state
            self.invocation_id = inv_id

    record_investigation_operation(Ctx("inv-1"), "read_project_file", evidence_id="FILE-01", project_inspected=True)
    assert state["investigation_state"]["status"] == "INVESTIGANDO"
    assert state["investigation_state"]["project_inspected"] is True
    assert state["investigation_state"]["operations_count"] == 1

    # Nova tarefa reinicia estado isolado
    inv2 = get_or_init_investigation(state, "inv-2", objective="Nova tarefa")
    assert inv2["status"] == "RECEBIDO"
    assert inv2["operations_count"] == 0


def test_2_mixed_profiles_research_plus_audit() -> None:
    """Perfis mistos expoem ferramentas de pesquisa + auditoria de codigo juntas."""
    all_tools = {t.__name__: FunctionTool(t) for t in root_agent.tools if hasattr(t, "__name__")}
    req = LlmRequest(
        contents=[
            genai_types.Content(
                role="user",
                parts=[genai_types.Part(text="Pesquise concorrentes e audite o Hero.jsx do Reserva")],
            )
        ],
        tools_dict=dict(all_tools),
    )
    allowed = apply_tool_profile_callback(req)
    assert "fetch_page_content" in allowed
    assert "search_web_references" in allowed
    assert "read_project_file" in allowed
    assert "write_frontend_file" not in allowed


def test_3_gap_recovery_to_blocked_and_honest_partial() -> None:
    """1a tentativa sem leitura entra em APROFUNDANDO; 2a entra em BLOQUEADO; parcial e aceito."""
    class Ctx:
        def __init__(self, inv: str) -> None:
            self.state: dict = {}
            self.invocation_id = inv

    ctx = Ctx("inv-rec-1")
    auto_register_search_results([{"title": "Ref", "url": "https://example.com/ref"}], ctx)
    resp = LlmResponse(
        content=genai_types.Content(role="model", parts=[genai_types.Part(text="Conclusao sem leitura.")])
    )

    from unittest.mock import MagicMock, patch

    fake_resp = MagicMock()
    fake_resp.status_code = 200
    fake_resp.url = "https://example.com/ref"
    fake_resp.headers = {"content-type": "text/html"}
    fake_resp.text = "<html><head><title>Ref</title></head><body><p>Conteudo real recuperado.</p></body></html>"

    with patch("alpha_design_agent.tools.document_reader.httpx.Client") as mock_client:
        mock_client.return_value.__enter__.return_value.get.return_value = fake_resp
        b1 = verify_research_evidence_callback(ctx, resp)
    assert b1 is not None
    # Nao deve emitir function_call sintetico sem thought_signature
    assert all(getattr(p, "function_call", None) is None for p in b1.content.parts)
    assert "EVIDÊNCIA DOCUMENTAL RECUPERADA AUTOMATICAMENTE" in b1.content.parts[-1].text
    assert ctx.state["investigation_state"]["status"] == "CONCLUIDO"

    # Sem candidatos lidos e com orcamento esgotado, bloqueia
    ctx2 = Ctx("inv-rec-2")
    auto_register_search_results([{"title": "Ref2", "url": "https://example.com/ref2"}], ctx2)
    ctx2.state["investigation_state"] = {
        "invocation_id": "inv-rec-2",
        "status": "APROFUNDANDO",
        "objective": "",
        "hypotheses": [],
        "evidences": [],
        "gaps": [],
        "contradictions": [],
        "operations_count": 1,
        "recovery_attempts": 1,
        "project_inspected": False,
        "sources_investigated": 0,
    }
    b2 = verify_research_evidence_callback(ctx2, resp)
    assert b2 is not None
    assert "BLOQUEIO DE PESQUISA INCOMPLETA" in b2.content.parts[0].text
    assert ctx2.state["investigation_state"]["status"] == "BLOQUEADO"

    resp_partial = LlmResponse(
        content=genai_types.Content(
            role="model",
            parts=[genai_types.Part(text="Entrega parcial: nao foi possivel acessar a pagina.")],
        )
    )
    assert verify_research_evidence_callback(ctx2, resp_partial) is None
    assert ctx2.state["investigation_state"]["status"] == "PARCIAL"


def test_5_http_400_does_not_retry_or_fallback() -> None:
    """Erro 400 INVALID_ARGUMENT nao deve disparar retry nem fallback para outro modelo."""
    from alpha_design_agent.resilience import _is_retryable_error

    class Err400(Exception):
        code = 400

    assert _is_retryable_error(Err400("400 INVALID_ARGUMENT: missing thought_signature")) is False


def test_4_comparative_sufficiency_requires_two_sources() -> None:
    """Comparacao com apenas 1 fonte investigada e bloqueada por insuficiencia comparativa."""
    class Ctx:
        def __init__(self, inv: str) -> None:
            self.state: dict = {
                "research_required_invocation": inv,
                "research_references": {
                    "https://example.com/a": {"invocation_id": inv, "state": "document_extracted"}
                },
            }
            self.invocation_id = inv

    ctx = Ctx("inv-comp-1")
    get_or_init_investigation(ctx.state, "inv-comp-1", objective="Compare duas fontes de agendamento")
    resp = LlmResponse(
        content=genai_types.Content(role="model", parts=[genai_types.Part(text="Comparando as fontes...")])
    )
    blocked = verify_research_evidence_callback(ctx, resp)
    assert blocked is not None
    assert "BLOQUEIO DE SUFICIÊNCIA COMPARATIVA" in blocked.content.parts[0].text
    assert ctx.state["investigation_state"]["status"] == "APROFUNDANDO"
