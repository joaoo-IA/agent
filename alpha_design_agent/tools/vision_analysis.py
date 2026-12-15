"""Ferramenta de analise visual multimodal de screenshots locais no Google ADK."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any, Optional

from google.adk.agents.callback_context import CallbackContext
from google.adk.models.llm_request import LlmRequest
from google.adk.models.llm_response import LlmResponse
from google.adk.tools.tool_context import ToolContext
from google.genai import types as genai_types

logger = logging.getLogger("alpha_design_agent.vision")

ALLOWED_SCREENSHOT_DIR = Path("artifacts/screenshots").resolve()
ALLOWED_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp"}
MAX_ANALYZE_CALLS_PER_SESSION = 6
PENDING_IMAGES_STATE_KEY = "pending_visual_images"

_analyze_call_count = 0


def reset_vision_limits() -> None:
    """Reseta o contador de chamadas (util em testes)."""
    global _analyze_call_count
    _analyze_call_count = 0


def _validate_authorized_image(path_str: str) -> Path:
    """Garante que o arquivo existe, tem extensao valida e esta no diretorio autorizado."""
    candidate = Path(path_str).resolve()
    if not candidate.is_relative_to(ALLOWED_SCREENSHOT_DIR):
        raise PermissionError(
            f"Acesso negado: '{path_str}' esta fora do diretorio autorizado "
            f"({ALLOWED_SCREENSHOT_DIR})."
        )
    if candidate.suffix.lower() not in ALLOWED_EXTENSIONS:
        raise ValueError(f"Extensao nao suportada para '{candidate.name}'.")
    if not candidate.is_file():
        raise FileNotFoundError(f"Screenshot nao encontrada: '{path_str}'.")
    return candidate


async def analyze_screenshot(
    image_paths: list[str],
    analysis_focus: str = "geral",
    tool_context: Optional[ToolContext] = None,
) -> dict[str, Any]:
    """Carrega uma ou mais screenshots locais autorizadas para analise visual multimodal.

    Args:
        image_paths: Lista de caminhos em artifacts/screenshots/ (1 para analise, 2+ para comparacao).
        analysis_focus: Foco visual ('geral', 'cores_tipografia', 'espacamento_hierarquia', 'comparacao').
        tool_context: Contexto injetado automaticamente pelo Google ADK.
    """
    global _analyze_call_count
    _analyze_call_count += 1
    if _analyze_call_count > MAX_ANALYZE_CALLS_PER_SESSION:
        return {
            "status": "error",
            "message": (
                f"Limite de {MAX_ANALYZE_CALLS_PER_SESSION} chamadas a analyze_screenshot "
                "atingido nesta sessao."
            ),
        }

    if not image_paths:
        return {"status": "error", "message": "Informe ao menos um caminho de screenshot."}

    loaded: list[dict[str, Any]] = []
    pending_payloads: list[dict[str, str]] = []

    for raw_path in image_paths[:4]:
        try:
            resolved = _validate_authorized_image(raw_path)
            data = resolved.read_bytes()
        except Exception as exc:
            return {"status": "error", "message": str(exc)}

        mime = "image/png" if resolved.suffix.lower() == ".png" else "image/jpeg"
        if resolved.suffix.lower() == ".webp":
            mime = "image/webp"

        if tool_context is not None:
            part = genai_types.Part.from_bytes(data=data, mime_type=mime)
            try:
                await tool_context.save_artifact(filename=resolved.name, artifact=part)
            except Exception as exc:
                logger.debug("save_artifact opcional falhou para %s: %s", resolved.name, exc)

        pending_payloads.append({"path": str(resolved), "mime_type": mime})
        loaded.append({"filename": resolved.name, "bytes": len(data), "mime_type": mime})

    if tool_context is not None:
        tool_context.state[PENDING_IMAGES_STATE_KEY] = pending_payloads

    return {
        "status": "success",
        "mode": "comparison" if len(loaded) > 1 else "single",
        "analysis_focus": analysis_focus,
        "images_loaded": loaded,
        "instruction": (
            "As imagens binarias foram anexadas a esta requisicao. "
            "Realize analise visual real (cores, tipografia, espacamentos, hierarquia, "
            "proporcoes, composicao e estetica), diferenciando-a da estrutura HTML."
        ),
    }


def inject_pending_images_callback(
    callback_context: CallbackContext, llm_request: LlmRequest
) -> Optional[LlmResponse]:
    """Anexa os bytes reais das screenshots pendentes ao LlmRequest antes da chamada ao Gemini."""
    pending = callback_context.state.get(PENDING_IMAGES_STATE_KEY)
    if not pending:
        return None
    callback_context.state[PENDING_IMAGES_STATE_KEY] = []

    parts: list[genai_types.Part] = [
        genai_types.Part(
            text=(
                "[SISTEMA - CONTEUDO VISUAL MULTIMODAL] "
                "Analise diretamente as screenshots reais anexadas abaixo:"
            )
        )
    ]
    for item in pending:
        img_path = Path(item["path"])
        if img_path.is_file() and img_path.resolve().is_relative_to(ALLOWED_SCREENSHOT_DIR):
            parts.append(
                genai_types.Part.from_bytes(
                    data=img_path.read_bytes(),
                    mime_type=item["mime_type"],
                )
            )

    if len(parts) > 1:
        llm_request.contents.append(genai_types.Content(role="user", parts=parts))

    return None
