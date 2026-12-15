"""Configuracao modular e fabrica de modelos para o Alpha Design Agent."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Any

from dotenv import load_dotenv

from .resilience import ResilientGeminiLlm

load_dotenv()

DEFAULT_MODEL_PROVIDER = "gemini"
DEFAULT_MODEL_ID = "gemini-3.5-flash-lite"
DEFAULT_FALLBACK_MODELS = ["gemini-3.1-flash-lite"]


def _parse_fallbacks(raw: str) -> list[str]:
    items = [m.strip() for m in raw.split(",") if m.strip()]
    return items or list(DEFAULT_FALLBACK_MODELS)


@dataclass(frozen=True)
class AgentSettings:
    """Configuracoes carregadas a partir de variaveis de ambiente."""

    model_provider: str = os.getenv("ALPHA_MODEL_PROVIDER", DEFAULT_MODEL_PROVIDER).strip().lower()
    model_id: str = os.getenv("ALPHA_MODEL_ID", DEFAULT_MODEL_ID).strip()
    fallback_models: list[str] = field(
        default_factory=lambda: _parse_fallbacks(
            os.getenv("ALPHA_FALLBACK_MODELS", ",".join(DEFAULT_FALLBACK_MODELS))
        )
    )


def resolve_model(settings: AgentSettings | None = None) -> Any:
    """Resolve o modelo configurado para o ADK com resiliencia e fallback."""
    cfg = settings or AgentSettings()

    if cfg.model_provider == "gemini":
        return ResilientGeminiLlm(
            model=cfg.model_id,
            fallback_models=cfg.fallback_models,
        )

    if cfg.model_provider == "litellm":
        from google.adk.models.lite_llm import LiteLlm

        return LiteLlm(model=cfg.model_id)

    raise ValueError(
        f"Provedor de modelo nao suportado: '{cfg.model_provider}'. "
        "Use 'gemini' ou 'litellm'."
    )
