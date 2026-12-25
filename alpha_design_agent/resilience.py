"""Resiliencia de API: retry com backoff + jitter, timeout e fallback de modelos."""

from __future__ import annotations

import asyncio
import logging
import random
import time
from typing import AsyncGenerator

from google.adk.models.base_llm import BaseLlm
from google.adk.models.google_llm import Gemini
from google.adk.models.llm_request import LlmRequest
from google.adk.models.llm_response import LlmResponse
from google.genai import types as genai_types

logger = logging.getLogger("alpha_design_agent.resilience")

RETRYABLE_STATUS_CODES = (429, 500, 503)


def _is_retryable_error(exc: Exception) -> bool:
    """Identifica erros transitorios (429, 500, 503, timeout ou rede). Nunca retenta 400."""
    status_code = getattr(exc, "code", None) or getattr(exc, "status_code", None)
    if status_code == 400:
        return False
    if status_code in RETRYABLE_STATUS_CODES:
        return True
    msg = str(exc).upper()
    if "400" in msg or "INVALID_ARGUMENT" in msg:
        return False
    return any(
        token in msg
        for token in ("429", "500", "503", "UNAVAILABLE", "RESOURCE_EXHAUSTED", "TIMEOUT")
    )


class AllModelsUnavailableError(RuntimeError):
    """Erro claro quando todos os modelos configurados falham apos retries."""


class ResilientGeminiLlm(BaseLlm):
    """Wrapper BaseLlm com retry exponencial, jitter, timeout e fallback."""

    fallback_models: list[str] = ["gemini-3.1-flash-lite"]
    max_attempts_per_model: int = 3
    initial_delay_seconds: float = 1.0
    backoff_factor: float = 2.0
    jitter_seconds: float = 0.4
    request_timeout_seconds: float = 45.0
    max_requests_per_session: int = 60

    _request_count: int = 0

    def _build_client(self, model_id: str) -> Gemini:
        return Gemini(
            model=model_id,
            retry_options=genai_types.HttpRetryOptions(
                attempts=1,  # Controle de retry gerenciado por este wrapper
            ),
        )

    async def generate_content_async(
        self, llm_request: LlmRequest, stream: bool = False
    ) -> AsyncGenerator[LlmResponse, None]:
        self._request_count += 1
        if self._request_count > self.max_requests_per_session:
            raise AllModelsUnavailableError(
                f"Limite de seguranca de {self.max_requests_per_session} requisicoes "
                "atingido nesta sessao para evitar loops ou consumo excessivo."
            )

        models_to_try = [self.model, *[m for m in self.fallback_models if m != self.model]]
        errors: list[str] = []

        for model_id in models_to_try:
            client = self._build_client(model_id)
            for attempt in range(1, self.max_attempts_per_model + 1):
                start = time.monotonic()
                try:
                    async with asyncio.timeout(self.request_timeout_seconds):
                        async for response in client.generate_content_async(
                            llm_request, stream=stream
                        ):
                            yield response
                    return
                except Exception as exc:
                    elapsed = round(time.monotonic() - start, 2)
                    err_info = f"{model_id} (tentativa {attempt}/{self.max_attempts_per_model}, {elapsed}s): {exc}"
                    errors.append(err_info)
                    logger.warning("Falha na chamada ao modelo: %s", err_info)

                    if not _is_retryable_error(exc):
                        raise
                    if attempt >= self.max_attempts_per_model:
                        break

                    delay = self.initial_delay_seconds * (self.backoff_factor ** (attempt - 1))
                    delay += random.uniform(0.0, self.jitter_seconds)
                    await asyncio.sleep(delay)

        raise AllModelsUnavailableError(
            "Todos os modelos Gemini configurados estao indisponiveis no momento "
            f"({', '.join(models_to_try)}). Tente novamente em instantes. "
            f"Detalhes: {' | '.join(errors[-3:])}"
        )
