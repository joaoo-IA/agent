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

from .research_registry import (
    consume_session_quota,
    mark_visual_analyzed_by_screenshots,
)

logger = logging.getLogger("alpha_design_agent.vision")

ALLOWED_SCREENSHOT_DIR = Path("artifacts/screenshots").resolve()
ALLOWED_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp"}
MAX_ANALYZE_CALLS_PER_SESSION = 6
PENDING_IMAGES_STATE_KEY = "pending_visual_images"
INJECTED_IMAGES_STATE_KEY = "injected_visual_images"
VISUAL_REQUIRED_STATE_KEY = "visual_inspection_required"
_VISUAL_CLAIM_TOKENS = (
    "na screenshot",
    "na imagem",
    "pela imagem",
    "observando a screenshot",
    "observando a imagem",
)
_VISUAL_LIMITATION_TOKENS = (
    "sem screenshot",
    "sem imagem",
    "nao foi possivel verificar",
    "não foi possível verificar",
    "nao houve inspecao visual",
    "não houve inspeção visual",
    "analise estatica",
    "análise estática",
    "somente codigo",
    "somente código",
)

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
    if tool_context is None:
        _analyze_call_count += 1
    allowed, _, _ = consume_session_quota(
        tool_context, "quota_analyze_calls", MAX_ANALYZE_CALLS_PER_SESSION, _analyze_call_count
    )
    if not allowed:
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
    artifact_errors: list[str] = []
    artifacts_saved = 0

    for raw_path in image_paths[:4]:
        try:
            resolved = _validate_authorized_image(raw_path)
            data = resolved.read_bytes()
        except Exception as exc:
            return {"status": "error", "message": str(exc)}

        mime = "image/png" if resolved.suffix.lower() == ".png" else "image/jpeg"
        if resolved.suffix.lower() == ".webp":
            mime = "image/webp"

        artifact_saved = False
        artifact_version: int | None = None
        artifact_error: str | None = None
        if tool_context is not None:
            part = genai_types.Part.from_bytes(data=data, mime_type=mime)
            try:
                artifact_version = await tool_context.save_artifact(
                    filename=resolved.name, artifact=part
                )
                artifact_saved = True
                artifacts_saved += 1
            except Exception as exc:
                artifact_error = str(exc)
                artifact_errors.append(f"{resolved.name}: {artifact_error}")
                logger.warning("Falha ao salvar artefato %s: %s", resolved.name, exc)

        pending_payloads.append({"path": str(resolved), "mime_type": mime})
        loaded.append(
            {
                "filename": resolved.name,
                "bytes": len(data),
                "mime_type": mime,
                "file_validated": True,
                "artifact_saved": artifact_saved,
                "artifact_version": artifact_version,
                "artifact_error": artifact_error,
            }
        )

    queued_for_gemini = False
    if tool_context is not None:
        tool_context.state[PENDING_IMAGES_STATE_KEY] = pending_payloads
        queued_for_gemini = True

    result: dict[str, Any] = {
        "status": "success",
        "mode": "comparison" if len(loaded) > 1 else "single",
        "analysis_focus": analysis_focus,
        "images_loaded": loaded,
        "queued_for_gemini": queued_for_gemini,
        "artifacts_saved_count": artifacts_saved,
        "artifact_errors": artifact_errors,
        "instruction": (
            "As imagens foram enfileiradas para injecao na entrada do Gemini. "
            "Realize analise visual real (cores, tipografia, espacamentos, hierarquia, "
            "proporcoes, composicao e estetica), diferenciando-a da estrutura HTML."
        ),
    }
    if artifacts_saved > 0:
        result["artifact_panel_hint"] = (
            "Screenshot salva como artefato ADK. No ADK Web, abra o painel 'Artifacts' para visualizar."
        )
    if not queued_for_gemini:
        result["warning"] = "tool_context ausente; bytes nao foram enfileirados para o Gemini."
    return result


def _get_invocation_id(ctx: CallbackContext) -> str:
    return str(getattr(ctx, "invocation_id", None) or "default")


def inject_pending_images_callback(
    callback_context: CallbackContext, llm_request: LlmRequest
) -> Optional[LlmResponse]:
    """Anexa os bytes reais das screenshots pendentes ao LlmRequest antes da chamada ao Gemini."""
    pending = callback_context.state.get(PENDING_IMAGES_STATE_KEY)
    if not pending:
        return None
    callback_context.state[PENDING_IMAGES_STATE_KEY] = []
    inv_id = _get_invocation_id(callback_context)
    callback_context.state[VISUAL_REQUIRED_STATE_KEY] = inv_id

    parts: list[genai_types.Part] = [
        genai_types.Part(
            text=(
                "[SISTEMA - CONTEUDO VISUAL MULTIMODAL] "
                "Analise diretamente as screenshots reais anexadas abaixo:"
            )
        )
    ]
    injected_names: list[str] = []
    for item in pending:
        img_path = Path(item["path"])
        if img_path.is_file() and img_path.resolve().is_relative_to(ALLOWED_SCREENSHOT_DIR):
            parts.append(
                genai_types.Part.from_bytes(
                    data=img_path.read_bytes(),
                    mime_type=item["mime_type"],
                )
            )
            injected_names.append(img_path.name)

    if len(parts) > 1:
        llm_request.contents.append(genai_types.Content(role="user", parts=parts))
        callback_context.state[INJECTED_IMAGES_STATE_KEY] = {
            "invocation_id": inv_id,
            "files": injected_names,
        }
        mark_visual_analyzed_by_screenshots(injected_names, callback_context.state)

    return None


def verify_visual_evidence_callback(
    callback_context: CallbackContext, llm_response: LlmResponse
) -> Optional[LlmResponse]:
    """Bloqueia respostas visuais sem evidencia injetada na tarefa atual."""
    if not llm_response.content or not llm_response.content.parts:
        return None

    # Chamadas de ferramentas intermediarias nao devem ser bloqueadas.
    if any(getattr(p, "function_call", None) is not None for p in llm_response.content.parts):
        return None

    inv_id = _get_invocation_id(callback_context)
    injected_record = callback_context.state.get(INJECTED_IMAGES_STATE_KEY)
    has_valid_evidence = (
        isinstance(injected_record, dict)
        and injected_record.get("invocation_id") == inv_id
        and bool(injected_record.get("files"))
    )
    if has_valid_evidence:
        return None

    visual_required = callback_context.state.get(VISUAL_REQUIRED_STATE_KEY) == inv_id
    text_parts = [p.text for p in llm_response.content.parts if getattr(p, "text", None)]
    full_text = "\n".join(text_parts).lower()
    segments = [seg.strip() for seg in full_text.replace("\n", ".").split(".") if seg.strip()]
    claims_visual = any(
        any(token in seg for token in _VISUAL_CLAIM_TOKENS)
        and not any(lim in seg for lim in _VISUAL_LIMITATION_TOKENS)
        for seg in segments
    )

    if visual_required or claims_visual:
        return LlmResponse(
            content=genai_types.Content(
                role="model",
                parts=[
                    genai_types.Part(
                        text=(
                            "[BLOQUEIO DE CONFIABILIDADE VISUAL] Nao foi possivel confirmar "
                            "a injecao dos bytes da screenshot nesta tarefa. A analise visual "
                            "foi bloqueada para evitar afirmacoes sem evidencia verificada. "
                            "Execute 'analyze_screenshot' com um arquivo valido ou limite a "
                            "analise ao codigo/DOM."
                        )
                    )
                ],
            )
        )

    return None
