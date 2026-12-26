"""Registro deterministico de referencias de pesquisa e protecao SSRF."""

from __future__ import annotations

import ipaddress
import re
import socket
from datetime import date
from typing import Any, Optional
from urllib.parse import urlparse

from google.adk.agents.callback_context import CallbackContext
from google.adk.models.llm_response import LlmResponse
from google.adk.tools.tool_context import ToolContext
from google.genai import types as genai_types

from .investigation_state import (
    MAX_RECOVERY_ATTEMPTS,
    get_or_init_investigation,
    record_investigation_operation,
    transition_investigation_state,
)

PREVIEW_PORT_MIN = 8100
PREVIEW_PORT_MAX = 8199
RESEARCH_BUDGET_MAX_QUERIES = 2
RESEARCH_BUDGET_MAX_REFS = 3
RESEARCH_STATE_KEY = "research_references"
RESEARCH_REQUIRED_KEY = "research_required_invocation"
PENDING_EVIDENCE_KEY = "pending_recovered_evidence"

VALID_STATES = {
    "found_in_search",
    "page_accessed",
    "document_extracted",
    "document_partial",
    "visually_analyzed",
    "access_failed",
}


def is_safe_public_url(url: str, allow_local_preview: bool = False) -> tuple[bool, str]:
    """Valida se a URL e publica e segura contra SSRF (ou preview local autorizado)."""
    if not url or not url.startswith(("http://", "https://")):
        return False, "Esquema invalido; use http:// ou https://."

    parsed = urlparse(url)
    host = (parsed.hostname or "").strip().lower()
    if not host:
        return False, "Hostname ausente."

    port = parsed.port
    is_local_host = host in {"localhost", "127.0.0.1", "::1"}
    if allow_local_preview and is_local_host and port is not None:
        if PREVIEW_PORT_MIN <= port <= PREVIEW_PORT_MAX:
            return True, "preview_local_autorizado"
        return False, f"Porta local {port} fora do intervalo de preview ({PREVIEW_PORT_MIN}-{PREVIEW_PORT_MAX})."

    if is_local_host or host.endswith((".local", ".internal", ".localhost")):
        return False, f"Destino interno bloqueado: '{host}'."

    try:
        ip = ipaddress.ip_address(host)
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast:
            return False, f"IP privado ou reservado bloqueado: '{host}'."
    except ValueError:
        # Hostname DNS: resolve apenas se nao for ambiente offline sem DNS
        try:
            infos = socket.getaddrinfo(host, None)
            for info in infos:
                addr = info[4][0]
                ip = ipaddress.ip_address(addr)
                if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast:
                    return False, f"DNS resolveu para IP interno/reservado bloqueado: '{addr}'."
        except socket.gaierror:
            pass

    return True, "ok"


def record_research_reference(
    url: str,
    product_name: str,
    pattern_observed: str,
    relevance: str,
    principle: str,
    application: str,
    limitations: str,
    confidence: str = "media",
    tool_context: Optional[ToolContext] = None,
) -> dict[str, Any]:
    """Registra sintese estruturada de uma referencia ja investigada na sessao.

    Nao permite promover estado para 'visually_analyzed' sem evidencia real de screenshot.
    """
    safe, reason = is_safe_public_url(url, allow_local_preview=False)
    if not safe:
        return {"status": "error", "message": f"URL bloqueada: {reason}"}

    conf = confidence.strip().lower()
    if conf not in {"alta", "media", "baixa"}:
        conf = "media"

    refs: dict[str, dict[str, Any]] = {}
    if tool_context is not None:
        refs = dict(tool_context.state.get(RESEARCH_STATE_KEY) or {})

    existing = refs.get(url, {})
    current_state = existing.get("state", "found_in_search")
    if current_state == "found_in_search" and conf == "alta":
        conf = "media"

    ref_id = existing.get("ref_id") or f"REF-{len(refs) + 1:02d}"
    entry = {
        "ref_id": ref_id,
        "product_name": product_name.strip(),
        "url": url,
        "queried_at": existing.get("queried_at") or date.today().isoformat(),
        "state": current_state,
        "viewport": existing.get("viewport"),
        "screenshot_path": existing.get("screenshot_path"),
        "pattern_observed": pattern_observed.strip(),
        "relevance": relevance.strip(),
        "principle": principle.strip(),
        "application": application.strip(),
        "limitations": limitations.strip(),
        "confidence": conf,
    }
    refs[url] = entry
    if tool_context is not None:
        tool_context.state[RESEARCH_STATE_KEY] = refs

    return {"status": "success", "reference": entry}


def consume_session_quota(
    tool_context: Optional[ToolContext],
    state_key: str,
    limit: int,
    fallback_count: int,
) -> tuple[bool, int, int]:
    """Contabiliza cota por sessao via tool_context.state quando disponivel.

    Retorna (permitido, usado, restante).
    """
    if tool_context is not None:
        used = int(tool_context.state.get(state_key, 0)) + 1
        if used > limit:
            return False, used - 1, 0
        tool_context.state[state_key] = used
        return True, used, max(0, limit - used)

    if fallback_count > limit:
        return False, fallback_count - 1, 0
    return True, fallback_count, max(0, limit - fallback_count)


def auto_register_search_results(
    results: list[dict[str, Any]],
    tool_context: Optional[ToolContext],
) -> None:
    """Registra automaticamente URLs retornadas pela busca com estado 'found_in_search'."""
    if tool_context is None:
        return
    inv_id = str(getattr(tool_context, "invocation_id", None) or "default")
    tool_context.state[RESEARCH_REQUIRED_KEY] = inv_id
    refs = dict(tool_context.state.get(RESEARCH_STATE_KEY) or {})
    for item in results:
        url = str(item.get("url", "")).strip()
        if not url or url in refs:
            continue
        refs[url] = {
            "ref_id": f"REF-{len(refs) + 1:02d}",
            "product_name": str(item.get("title", ""))[:60],
            "url": url,
            "queried_at": date.today().isoformat(),
            "state": "found_in_search",
            "invocation_id": inv_id,
            "viewport": None,
            "screenshot_path": None,
            "confidence": "baixa",
        }
    tool_context.state[RESEARCH_STATE_KEY] = refs


def auto_register_page_access(
    url: str,
    viewport: str,
    screenshot_path: str | None,
    render_healthy: bool,
    tool_context: Optional[ToolContext],
) -> None:
    """Atualiza automaticamente o estado da referencia apos navegacao Playwright."""
    if tool_context is None:
        return
    inv_id = str(getattr(tool_context, "invocation_id", None) or "default")
    refs = dict(tool_context.state.get(RESEARCH_STATE_KEY) or {})
    entry = dict(refs.get(url) or {
        "ref_id": f"REF-{len(refs) + 1:02d}",
        "product_name": urlparse(url).netloc or url,
        "url": url,
        "queried_at": date.today().isoformat(),
    })
    entry["invocation_id"] = inv_id
    entry["viewport"] = viewport
    entry["screenshot_path"] = screenshot_path
    entry["state"] = "page_accessed" if render_healthy else "access_failed"
    refs[url] = entry
    tool_context.state[RESEARCH_STATE_KEY] = refs


def auto_register_document_access(
    requested_url: str,
    final_url: str,
    content_hash: str,
    sections_count: int,
    success: bool,
    truncated: bool,
    error_reason: str,
    tool_context: Optional[ToolContext],
) -> None:
    """Registra evidencia documental apos fetch_page_content."""
    if tool_context is None:
        return
    inv_id = str(getattr(tool_context, "invocation_id", None) or "default")
    refs = dict(tool_context.state.get(RESEARCH_STATE_KEY) or {})
    key = requested_url
    entry = dict(refs.get(key) or {
        "ref_id": f"REF-{len(refs) + 1:02d}",
        "product_name": urlparse(final_url).netloc or final_url,
        "url": final_url,
        "queried_at": date.today().isoformat(),
    })
    entry["invocation_id"] = inv_id
    entry["operation"] = "fetch_page_content"
    entry["content_hash"] = content_hash
    entry["sections_count"] = sections_count
    entry["limitations"] = error_reason or ("conteudo_truncado" if truncated else "")
    if not success:
        entry["state"] = "access_failed"
    elif truncated:
        entry["state"] = "document_partial"
    else:
        entry["state"] = "document_extracted"
    refs[key] = entry
    tool_context.state[RESEARCH_STATE_KEY] = refs
    record_investigation_operation(
        tool_context,
        "fetch_page_content",
        evidence_id=entry["ref_id"] if success else "",
    )


def inject_recovered_evidence_callback(
    callback_context: CallbackContext, llm_request: Any
) -> None:
    """Injeta evidencia recuperada no LlmRequest para o modelo interpretar antes de concluir."""
    pending = callback_context.state.get(PENDING_EVIDENCE_KEY)
    if not isinstance(pending, dict):
        return
    inv_id = str(getattr(callback_context, "invocation_id", None) or "default")
    if pending.get("invocation_id") != inv_id:
        return
    callback_context.state[PENDING_EVIDENCE_KEY] = None
    llm_request.contents.append(
        genai_types.Content(
            role="user",
            parts=[
                genai_types.Part(
                    text=(
                        "[SISTEMA - EVIDÊNCIA DOCUMENTAL RECUPERADA PARA INTERPRETAÇÃO]\n"
                        f"Fonte: {pending.get('url')} (hash: {pending.get('content_hash')})\n"
                        f"Título: {pending.get('title')}\n"
                        f"Trecho:\n{pending.get('excerpt')}\n\n"
                        "Interprete esta evidência e conclua sua resposta fundamentada."
                    )
                )
            ],
        )
    )


def mark_visual_analyzed_by_screenshots(
    screenshot_paths: list[str],
    state: dict[str, Any],
) -> None:
    """Promove para 'visually_analyzed' apenas referencias cuja screenshot foi injetada."""
    refs = dict(state.get(RESEARCH_STATE_KEY) or {})
    if not refs or not screenshot_paths:
        return
    names = {p.replace("\\", "/").split("/")[-1] for p in screenshot_paths}
    changed = False
    for url, entry in refs.items():
        sp = str(entry.get("screenshot_path") or "").replace("\\", "/").split("/")[-1]
        if sp and sp in names and entry.get("state") == "page_accessed":
            entry["state"] = "visually_analyzed"
            changed = True
    if changed:
        state[RESEARCH_STATE_KEY] = refs


def verify_research_evidence_callback(
    callback_context: CallbackContext, llm_response: LlmResponse
) -> Optional[LlmResponse]:
    """Verifica rastreabilidade de metricas e conclusao honesta de pesquisa externa."""
    if not llm_response.content or not llm_response.content.parts:
        return None
    if any(getattr(p, "function_call", None) is not None for p in llm_response.content.parts):
        return None

    inv_id = str(getattr(callback_context, "invocation_id", None) or "default")
    text_parts = [p.text for p in llm_response.content.parts if getattr(p, "text", None)]
    full_text = "\n".join(text_parts)
    low = full_text.lower()

    warnings: list[str] = []

    # 1. Metricas percentuais sem URL e sem classificacao como hipotese
    has_percent = bool(re.search(r"\b\d+(?:[.,]\d+)?\s*%", full_text))
    has_url = bool(re.search(r"https?://\S+", full_text))
    has_hypothesis_marker = any(
        tok in low for tok in ("hipotese", "hipótese", "estimativa", "nao verificado", "não verificado")
    )
    if has_percent and not has_url and not has_hypothesis_marker:
        warnings.append(
            "[AVISO DE MÉTRICA SEM FONTE] Percentuais apresentados sem URL identificável; "
            "considere-os hipóteses não verificadas."
        )

    # 2. Pesquisa exigida sem nenhuma referencia efetivamente acessada
    if callback_context.state.get(RESEARCH_REQUIRED_KEY) == inv_id:
        inv = get_or_init_investigation(callback_context.state, inv_id)
        refs = callback_context.state.get(RESEARCH_STATE_KEY) or {}
        investigated = [
            r for r in refs.values()
            if r.get("invocation_id") == inv_id
            and r.get("state") in {"page_accessed", "document_extracted", "document_partial", "visually_analyzed"}
        ]
        honest_partial = any(
            tok in low for tok in ("parcial", "nao foi possivel", "não foi possível", "falha de acesso", "limitacao", "limitação")
        )
        if not investigated and not honest_partial:
            candidates = [
                r.get("url")
                for r in refs.values()
                if r.get("invocation_id") == inv_id
                and r.get("state") == "found_in_search"
                and r.get("url")
            ]
            if inv["recovery_attempts"] < MAX_RECOVERY_ATTEMPTS and candidates:
                inv["recovery_attempts"] += 1
                transition_investigation_state(
                    callback_context.state,
                    inv_id,
                    "APROFUNDANDO",
                    gap="Recuperacao automatica: leitura documental executada deterministicamente.",
                )
                from .document_reader import fetch_page_content

                last_err = "erro desconhecido"
                for cand_url in candidates[:2]:
                    doc_res = fetch_page_content(cand_url, tool_context=callback_context)
                    if doc_res.get("status") == "success":
                        secs = doc_res.get("sections_returned") or []
                        excerpt = secs[0]["text"][:1200] if secs else ""
                        callback_context.state[PENDING_EVIDENCE_KEY] = {
                            "invocation_id": inv_id,
                            "url": doc_res.get("final_url"),
                            "title": doc_res.get("title"),
                            "content_hash": doc_res.get("content_hash"),
                            "excerpt": excerpt,
                        }
                        transition_investigation_state(callback_context.state, inv_id, "VERIFICANDO")
                        return LlmResponse(
                            content=genai_types.Content(
                                role="model",
                                parts=[
                                    genai_types.Part(
                                        text=(
                                            f"[SISTEMA - CONTINUACAO INVESTIGATIVA] Evidencia de "
                                            f"{doc_res.get('final_url')} recuperada; encaminhando ao modelo para interpretacao."
                                        )
                                    )
                                ],
                            )
                        )
                    last_err = doc_res.get("message", "erro")

                transition_investigation_state(
                    callback_context.state,
                    inv_id,
                    "PARCIAL",
                    gap=f"Falha na recuperacao automatica: {last_err}",
                )
                return LlmResponse(
                    content=genai_types.Content(
                        role="model",
                        parts=[
                            genai_types.Part(
                                text=(
                                    f"[RESULTADO PARCIAL] Tentativa automatica de leitura falhou "
                                    f"({last_err}). Nenhuma conclusao externa foi validada."
                                )
                            )
                        ],
                    )
                )

            transition_investigation_state(
                callback_context.state,
                inv_id,
                "BLOQUEADO",
                gap="Orcamento de recuperacao esgotado sem leitura real.",
            )
            return LlmResponse(
                content=genai_types.Content(
                    role="model",
                    parts=[
                        genai_types.Part(
                            text=(
                                "[BLOQUEIO DE PESQUISA INCOMPLETA] Nenhuma fonte externa foi "
                                "efetivamente lida ou acessada nesta tarefa (apenas resultados de busca). "
                                "Use 'fetch_page_content' ou 'inspect_page_with_playwright' antes de concluir, "
                                "ou entregue explicitamente como resultado parcial."
                            )
                        )
                    ],
                )
            )
        is_comparative = any(tok in inv.get("objective", "").lower() for tok in ("compar", "duas fontes", "diferencas", "diferenças"))
        if is_comparative and len(investigated) < 2 and not honest_partial:
            transition_investigation_state(
                callback_context.state,
                inv_id,
                "APROFUNDANDO",
                gap="Comparacao exige ao menos 2 fontes investigadas.",
            )
            return LlmResponse(
                content=genai_types.Content(
                    role="model",
                    parts=[
                        genai_types.Part(
                            text=(
                                "[BLOQUEIO DE SUFICIÊNCIA COMPARATIVA] A tarefa exige comparacao "
                                "entre fontes, mas apenas 1 fonte foi efetivamente investigada. "
                                "Investigue uma segunda fonte ou entregue como resultado parcial."
                            )
                        )
                    ],
                )
            )

        transition_investigation_state(
            callback_context.state,
            inv_id,
            "PARCIAL" if (honest_partial and not investigated) else "CONCLUIDO",
        )

    if warnings:
        llm_response.content.parts.append(genai_types.Part(text="\n\n" + "\n".join(warnings)))
        return llm_response
    return None
