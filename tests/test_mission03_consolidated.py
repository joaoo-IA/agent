"""Testes offline da Missao Consolidada 02 + 03."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

from google.adk.models.llm_response import LlmResponse
from google.genai import types as genai_types

from alpha_design_agent.tools import verify_research_evidence_callback
from alpha_design_agent.tools.research_registry import auto_register_search_results
from alpha_design_agent.tools.web_search import _normalize_url


def test_1_ddg_uddg_redirect_unwrapped_prevents_410() -> None:
    """Extrai URL real de redirects /l/?uddg= do DuckDuckGo."""
    raw = "/l/?uddg=https%3A%2F%2Fen.wikipedia.org%2Fwiki%2FUsability&rut=abc"
    assert _normalize_url(raw) == "https://en.wikipedia.org/wiki/Usability"


def test_2_adaptive_recovery_falls_back_to_second_candidate_on_403() -> None:
    """Se a 1a URL retornar 403, recuperacao automatica tenta a 2a candidata sem functionCall sintetico."""
    class Ctx:
        def __init__(self, inv: str) -> None:
            self.state: dict = {}
            self.invocation_id = inv

    ctx = Ctx("inv-m3-1")
    auto_register_search_results(
        [
            {"title": "Wiki", "url": "https://example.com/blocked-403"},
            {"title": "Docs", "url": "https://example.com/ok-docs"},
        ],
        ctx,
    )
    resp = LlmResponse(
        content=genai_types.Content(role="model", parts=[genai_types.Part(text="Conclusao inicial.")])
    )

    resp_403 = MagicMock()
    resp_403.status_code = 403
    resp_403.url = "https://example.com/blocked-403"
    resp_403.headers = {"content-type": "text/html"}

    resp_ok = MagicMock()
    resp_ok.status_code = 200
    resp_ok.url = "https://example.com/ok-docs"
    resp_ok.headers = {"content-type": "text/html"}
    resp_ok.text = "<html><head><title>Docs</title></head><body><p>Conteudo real da segunda fonte.</p></body></html>"

    with patch("alpha_design_agent.tools.document_reader.httpx.Client") as mock_client:
        mock_client.return_value.__enter__.return_value.get.side_effect = [resp_403, resp_ok]
        out = verify_research_evidence_callback(ctx, resp)

    assert out is not None
    assert all(getattr(p, "function_call", None) is None for p in out.content.parts)
    assert "CONTINUACAO INVESTIGATIVA" in out.content.parts[-1].text
    assert ctx.state["pending_recovered_evidence"]["url"] == "https://example.com/ok-docs"
    assert ctx.state["research_references"]["https://example.com/blocked-403"]["state"] == "access_failed"
    assert ctx.state["research_references"]["https://example.com/ok-docs"]["state"] == "document_extracted"
    assert ctx.state["investigation_state"]["status"] == "VERIFICANDO"
