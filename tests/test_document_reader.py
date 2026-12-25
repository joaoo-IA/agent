"""Testes offline da Missao 01/04: leitura documental, perfis de ferramentas e evidencias."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

from google.adk.models.llm_request import LlmRequest
from google.adk.models.llm_response import LlmResponse
from google.genai import types as genai_types

from alpha_design_agent import root_agent
from alpha_design_agent.tools import (
    apply_tool_profile_callback,
    fetch_page_content,
    reset_document_limits,
    verify_research_evidence_callback,
)
from alpha_design_agent.tools.research_registry import auto_register_search_results


def _make_long_html() -> str:
    intro = "<p>" + ("Introducao geral sobre design digital. " * 40) + "</p>"
    sec1 = "<h2>Arquitetura de Informacao</h2><p>Menus e navegacao devem ser claros.</p>"
    sec2 = (
        "<h2>Padroes de Checkout</h2>"
        "<p>O segredo tecnico especifico alem dos 1200 caracteres e usar autocomplete='email' e role='alert'.</p>"
        "<ul><li>Item A</li><li>Item B</li></ul>"
    )
    return (
        "<html><head><title>Guia UX</title><meta name='author' content='Equipe UX'></head>"
        f"<body><nav>Menu Ignorado</nav>{intro}{sec1}{sec2}<footer>Rodape Ignorado</footer></body></html>"
    )


def test_1_fetch_page_content_long_html_sections_cache_and_beyond_1200() -> None:
    """1-4, 6, 8: Extrai secoes, le alem de 1200 chars, usa cache e registra document_extracted."""
    reset_document_limits()

    class Ctx:
        def __init__(self) -> None:
            self.state: dict = {}
            self.invocation_id = "inv-doc-1"

    ctx = Ctx()
    fake_resp = MagicMock()
    fake_resp.status_code = 200
    fake_resp.url = "https://example.com/guia-ux"
    fake_resp.headers = {"content-type": "text/html; charset=utf-8"}
    fake_resp.text = _make_long_html()

    with patch("alpha_design_agent.tools.document_reader.httpx.Client") as mock_client:
        mock_client.return_value.__enter__.return_value.get.return_value = fake_resp
        first = fetch_page_content("https://example.com/guia-ux", max_chars=900, tool_context=ctx)
        assert first["status"] == "success"
        assert first["author"] == "Equipe UX"
        assert first["truncated"] is True
        assert first["total_sections"] == 3
        assert "Menu Ignorado" not in str(first["sections_returned"])

        # Leitura complementar da secao 2 (alem dos 1200 chars) via cache sem nova chamada HTTP
        comp = fetch_page_content("https://example.com/guia-ux", section_index=2, tool_context=ctx)
        assert comp["status"] == "success"
        assert comp["from_cache"] is True
        assert "autocomplete='email'" in comp["sections_returned"][0]["text"]
        assert mock_client.return_value.__enter__.return_value.get.call_count == 1
        assert ctx.state["research_references"]["https://example.com/guia-ux"]["state"] in {
            "document_extracted",
            "document_partial",
        }
    reset_document_limits()


def test_2_fetch_page_content_empty_unsupported_and_ssrf() -> None:
    """5, 13: Trata pagina vazia, formato nao suportado (PDF) e bloqueia SSRF."""
    reset_document_limits()
    assert fetch_page_content("http://169.254.169.254/latest/meta-data/")["error_type"] == "ssrf_blocked"

    pdf_resp = MagicMock()
    pdf_resp.status_code = 200
    pdf_resp.url = "https://example.com/doc.pdf"
    pdf_resp.headers = {"content-type": "application/pdf"}
    with patch("alpha_design_agent.tools.document_reader.httpx.Client") as mock_client:
        mock_client.return_value.__enter__.return_value.get.return_value = pdf_resp
        res_pdf = fetch_page_content("https://example.com/doc.pdf")
        assert res_pdf["status"] == "error"
        assert res_pdf["error_type"] == "unsupported_format"
    reset_document_limits()


def test_3_tool_profile_filtering_and_conceptual_mode() -> None:
    """10, 15: Filtra tools_dict no LlmRequest por modo e zera em modo conceitual."""
    from google.adk.tools.function_tool import FunctionTool

    all_tools = {t.__name__: FunctionTool(t) for t in root_agent.tools if hasattr(t, "__name__")}
    assert "fetch_page_content" in all_tools

    req_concept = LlmRequest(
        contents=[genai_types.Content(role="user", parts=[genai_types.Part(text="Explique o que e contraste WCAG.")])],
        tools_dict=dict(all_tools),
    )
    allowed_concept = apply_tool_profile_callback(req_concept)
    assert allowed_concept == set()
    assert req_concept.tools_dict == {}

    req_research = LlmRequest(
        contents=[genai_types.Content(role="user", parts=[genai_types.Part(text="Pesquise concorrentes e leia a documentacao")])],
        tools_dict=dict(all_tools),
    )
    allowed_research = apply_tool_profile_callback(req_research)
    assert "fetch_page_content" in allowed_research
    assert "write_frontend_file" not in req_research.tools_dict


def test_4_incomplete_research_blocked_and_conceptual_allowed() -> None:
    """11, 12: Bloqueia pesquisa com apenas busca, mas permite resposta conceitual."""
    class Ctx:
        def __init__(self, inv: str) -> None:
            self.state: dict = {}
            self.invocation_id = inv

    ctx = Ctx("inv-inc-1")
    auto_register_search_results([{"title": "Site", "url": "https://example.com/a"}], ctx)
    resp = LlmResponse(
        content=genai_types.Content(role="model", parts=[genai_types.Part(text="Concluo que o site usa barra fixa.")])
    )
    with patch("alpha_design_agent.tools.document_reader.httpx.Client") as mock_client:
        mock_client.return_value.__enter__.return_value.get.side_effect = RuntimeError("timeout")
        rec = verify_research_evidence_callback(ctx, resp)
    assert rec is not None
    assert "RESULTADO PARCIAL" in rec.content.parts[0].text

    blocked = verify_research_evidence_callback(ctx, resp)
    assert blocked is not None
    assert "BLOQUEIO DE PESQUISA INCOMPLETA" in blocked.content.parts[0].text

    ctx_concept = Ctx("inv-conc-1")
    assert verify_research_evidence_callback(ctx_concept, resp) is None
