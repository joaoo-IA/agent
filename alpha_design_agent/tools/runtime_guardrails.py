"""Guardrails deterministicos baseados em operacoes reais, contexto unico e verificacao."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Optional

from google.adk.agents.callback_context import CallbackContext
from google.adk.models.llm_response import LlmResponse
from google.adk.tools.tool_context import ToolContext
from google.genai import types as genai_types

ACTIVE_PROJECT_KEY = "active_project_context"
MAX_DEV_RECOVERY_ATTEMPTS = 2


def get_or_init_project_context(
    state: dict[str, Any],
    write_root: str = "",
) -> dict[str, Any]:
    """Mantem identidade unica do projeto ativo; invalida evidencias se o projeto mudar."""
    ctx = state.get(ACTIVE_PROJECT_KEY)
    if isinstance(ctx, dict) and (not write_root or ctx.get("write_root") == write_root):
        return ctx

    fresh = {
        "write_root": write_root,
        "files_written": [],
        "last_write_seq": 0,
        "last_validated_seq": 0,
        "last_render_healthy": None,
        "last_render_issues": [],
        "dev_recovery_attempts": 0,
    }
    state[ACTIVE_PROJECT_KEY] = fresh
    return fresh


def record_write_operation(
    tool_context: Optional[ToolContext],
    write_root: str,
    rel_path: str,
) -> None:
    """Registra escrita real e invalida validacoes visuais anteriores."""
    if tool_context is None or not hasattr(tool_context, "state"):
        return
    ctx = get_or_init_project_context(tool_context.state, write_root)
    if rel_path not in ctx["files_written"]:
        ctx["files_written"].append(rel_path)
    ctx["last_write_seq"] += 1
    ctx["last_render_healthy"] = None
    tool_context.state[ACTIVE_PROJECT_KEY] = ctx


def record_playwright_validation(
    tool_context: Optional[ToolContext],
    render_healthy: bool,
    render_issues: list[str],
) -> None:
    """Vincula resultado real do Playwright a versao atual dos arquivos."""
    if tool_context is None or not hasattr(tool_context, "state"):
        return
    ctx = get_or_init_project_context(tool_context.state)
    ctx["last_validated_seq"] = ctx["last_write_seq"]
    ctx["last_render_healthy"] = render_healthy
    ctx["last_render_issues"] = list(render_issues)
    tool_context.state[ACTIVE_PROJECT_KEY] = ctx


def check_static_frontend_compatibility(root: Path) -> dict[str, Any]:
    """Verifica compatibilidade de projeto estatico antes do preview."""
    issues: list[str] = []
    html_files = list(root.glob("*.html"))
    css_files = list(root.glob("*.css"))

    html_combined = "\n".join(p.read_text(encoding="utf-8", errors="ignore") for p in html_files)
    css_combined = "\n".join(p.read_text(encoding="utf-8", errors="ignore") for p in css_files)

    has_tailwind_directive = "@tailwind" in css_combined
    has_tailwind_cdn = "cdn.tailwindcss.com" in html_combined
    if has_tailwind_directive and not has_tailwind_cdn:
        issues.append("Diretivas @tailwind encontradas no CSS sem compilacao ou CDN no HTML.")

    if re.search(r'<script[^>]+src=["\']/src/main\.(jsx|tsx|ts|js)["\']', html_combined):
        issues.append("Shell React/Vite (/src/main.*) detectado em servidor estatico sem build.")

    for ref in re.findall(r'(?:href|src)=["\']([^"\':#?]+)["\']', html_combined):
        if ref.startswith("//"):
            continue
        target = (root / ref.lstrip("/")).resolve()
        if target.is_relative_to(root.resolve()) and not target.exists():
            issues.append(f"Asset ou arquivo local referenciado nao encontrado: '{ref}'.")

    return {"compatible": len(issues) == 0, "issues": issues}


def verify_delivery_claims_callback(
    callback_context: CallbackContext, llm_response: LlmResponse
) -> Optional[LlmResponse]:
    """Verificador deterministico baseado em operacoes reais (sem listas fixas de nomes)."""
    if not llm_response.content or not llm_response.content.parts:
        return None
    if any(getattr(p, "function_call", None) is not None for p in llm_response.content.parts):
        return None

    ctx = callback_context.state.get(ACTIVE_PROJECT_KEY)
    if not isinstance(ctx, dict) or ctx.get("last_write_seq", 0) == 0:
        return None

    needs_validation = ctx.get("last_validated_seq", 0) < ctx["last_write_seq"]
    render_failed = ctx.get("last_render_healthy") is False

    if needs_validation or render_failed:
        attempts = int(ctx.get("dev_recovery_attempts", 0))
        reason = (
            "Alteracoes ainda nao validadas no Playwright apos a ultima edicao."
            if needs_validation
            else f"Falhas de renderizacao detectadas: {', '.join(ctx.get('last_render_issues') or ['erro'])}."
        )
        if attempts < MAX_DEV_RECOVERY_ATTEMPTS:
            ctx["dev_recovery_attempts"] = attempts + 1
            callback_context.state[ACTIVE_PROJECT_KEY] = ctx
            inv_id = str(getattr(callback_context, "invocation_id", None) or "default")
            callback_context.state["pending_recovered_evidence"] = {
                "invocation_id": inv_id,
                "url": "preview_local",
                "title": "Verificacao Frontend Obrigatoria",
                "content_hash": f"seq-{ctx['last_write_seq']}",
                "excerpt": f"{reason} Execute start_local_preview + inspect_page_with_playwright e corrija antes de concluir.",
            }
            return LlmResponse(
                content=genai_types.Content(
                    role="model",
                    parts=[
                        genai_types.Part(
                            text=f"[CONTINUACAO DE VERIFICACAO FRONTEND] {reason}"
                        )
                    ],
                )
            )

        return LlmResponse(
            content=genai_types.Content(
                role="model",
                parts=[
                    genai_types.Part(
                        text=(
                            f"[BLOQUEIO DE VERIFICAÇÃO FRONTEND] Limite de {MAX_DEV_RECOVERY_ATTEMPTS} "
                            f"tentativas de autocorrecao atingido. Pendencia: {reason}"
                        )
                    )
                ],
            )
        )

    return None
