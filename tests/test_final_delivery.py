"""Testes finais da Missao Definitiva: /go/v1/ e continuacao real via AlphaOrchestratorAgent."""

from __future__ import annotations

import asyncio
from typing import AsyncGenerator
from unittest.mock import MagicMock, patch

from google.adk.agents.llm_agent import Agent
from google.adk.models.base_llm import BaseLlm
from google.adk.models.llm_request import LlmRequest
from google.adk.models.llm_response import LlmResponse
from google.adk.runners import InMemoryRunner
from google.genai import types as genai_types

from alpha_design_agent.agent import (
    AlphaOrchestratorAgent,
    _after_model_pipeline,
    _before_model_pipeline,
)
from alpha_design_agent.tools import (
    fetch_page_content,
    search_web_references,
)
from alpha_design_agent.tools.research_registry import auto_register_search_results
from alpha_design_agent.tools.web_search import _normalize_url


def test_1_ddg_go_v1_redirect_unwrapped() -> None:
    """Normaliza /go/v1/ do DuckDuckGo para o destino real."""
    raw = "/go/v1/?uddg=https%3A%2F%2Fexample.com%2Fdocs&rut=xyz"
    assert _normalize_url(raw) == "https://example.com/docs"


def test_2_orchestrator_continues_and_model_interprets_recovered_evidence() -> None:
    """Comprova que a evidencia recuperada chega a uma nova chamada do modelo antes de concluir."""
    class SimulatedContinuationLlm(BaseLlm):
        calls: int = 0
        saw_recovered_evidence: bool = False
        saw_actual_content: bool = False

        async def generate_content_async(
            self, llm_request: LlmRequest, stream: bool = False
        ) -> AsyncGenerator[LlmResponse, None]:
            self.calls += 1
            if self.calls == 1:
                yield LlmResponse(
                    content=genai_types.Content(
                        role="model",
                        parts=[
                            genai_types.Part(
                                function_call=genai_types.FunctionCall(
                                    name="search_web_references",
                                    args={"query": "ux", "validate_urls": False},
                                )
                            )
                        ],
                    )
                )
                return
            if self.calls == 2:
                yield LlmResponse(
                    content=genai_types.Content(
                        role="model",
                        parts=[genai_types.Part(text="Conclusao prematura sem ler.")],
                    )
                )
                return

            all_text = "\n".join(
                p.text
                for c in llm_request.contents
                for p in (c.parts or [])
                if getattr(p, "text", None)
            )
            self.saw_recovered_evidence = "EVIDÊNCIA DOCUMENTAL RECUPERADA PARA INTERPRETAÇÃO" in all_text
            self.saw_actual_content = "Evidencia real lida." in all_text
            yield LlmResponse(
                content=genai_types.Content(
                    role="model",
                    parts=[genai_types.Part(text="Sintese final baseada na evidencia https://example.com/artigo.")],
                )
            )

    sim_llm = SimulatedContinuationLlm(model="sim-gemini")
    inner = Agent(
        model=sim_llm,
        name="sim_inner",
        instruction="Teste",
        before_model_callback=_before_model_pipeline,
        after_model_callback=_after_model_pipeline,
        tools=[search_web_references, fetch_page_content],
    )
    orch = AlphaOrchestratorAgent(
        name="sim_orch",
        description="Teste",
        inner_agent=inner,
        sub_agents=[inner],
    )

    async def _run() -> tuple[str, dict]:
        runner = InMemoryRunner(agent=orch, app_name="test_cont")
        await runner.session_service.create_session(
            app_name="test_cont", user_id="u1", session_id="s1"
        )

        fake_resp = MagicMock()
        fake_resp.status_code = 200
        fake_resp.url = "https://example.com/artigo"
        fake_resp.headers = {"content-type": "text/html"}
        fake_resp.text = "<html><head><title>Artigo UX</title></head><body><p>Evidencia real lida.</p></body></html>"

        final_text = ""
        with patch("alpha_design_agent.tools.web_search.DDGS") as mock_ddgs, patch(
            "alpha_design_agent.tools.document_reader.httpx.Client"
        ) as mock_client:
            mock_ddgs.return_value.text.return_value = [
                {"title": "Artigo", "href": "https://example.com/artigo", "body": "snippet"}
            ]
            mock_client.return_value.__enter__.return_value.get.return_value = fake_resp
            async for ev in runner.run_async(
                user_id="u1",
                session_id="s1",
                new_message=genai_types.Content(
                    role="user", parts=[genai_types.Part(text="Pesquise sobre UX")]
                ),
            ):
                if getattr(ev, "is_final_response", lambda: False)():
                    if ev.content and ev.content.parts:
                        final_text = ev.content.parts[0].text or ""
        updated_sess = await runner.session_service.get_session(
            app_name="test_cont", user_id="u1", session_id="s1"
        )
        return final_text, dict(updated_sess.state) if updated_sess else {}

    final_text, final_state = asyncio.run(_run())
    assert sim_llm.calls >= 3
    assert sim_llm.saw_recovered_evidence is True
    assert sim_llm.saw_actual_content is True
    assert "Sintese final" in final_text
    assert "Conclusao prematura" not in final_text
    assert final_state["investigation_state"]["status"] == "CONCLUIDO"
