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

PREVIEW_PORT_MIN = 8100
PREVIEW_PORT_MAX = 8199
RESEARCH_BUDGET_MAX_QUERIES = 2
RESEARCH_BUDGET_MAX_REFS = 3
RESEARCH_STATE_KEY = "research_references"
RESEARCH_REQUIRED_KEY = "research_required_invocation"
OPERATIONS_STATE_KEY = "operational_ledger"

VALID_STATES = {"found_in_search", "page_accessed", "visually_analyzed", "access_failed"}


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


def record_operation(
    tool_context: Optional[ToolContext],
    tool_name: str,
    status: str,
    requested_url: str | None = None,
    final_url: str | None = None,
    error: str | None = None,
    cached: bool = False,
) -> None:
    """Registra operacao real executada na sessao para rastreabilidade."""
    if tool_context is None:
        return
    inv_id = str(getattr(tool_context, "invocation_id", None) or "default")
    ledger = list(tool_context.state.get(OPERATIONS_STATE_KEY) or [])
    ledger.append(
        {
            "seq": len(ledger) + 1,
            "invocation_id": inv_id,
            "tool": tool_name,
            "status": status,
            "requested_url": requested_url,
            "final_url": final_url,
            "error": error,
            "cached": cached,
        }
    )
    tool_context.state[OPERATIONS_STATE_KEY] = ledger[-50:]


def get_operational_summary(
    state: dict[str, Any],
    invocation_id: str | None = None,
) -> dict[str, Any]:
    """Consolida operacoes, referencias (atuais vs historicas) e cotas do estado."""
    inv_id = str(invocation_id or "default")
    ledger = list(state.get(OPERATIONS_STATE_KEY) or [])
    refs = dict(state.get(RESEARCH_STATE_KEY) or {})
    current_refs = [r for r in refs.values() if r.get("invocation_id") == inv_id]
    historical_refs = [r for r in refs.values() if r.get("invocation_id") != inv_id]
    quotas = {
        "search_used": state.get("quota_search_calls", "indisponivel"),
        "browser_used": state.get("quota_browser_calls", "indisponivel"),
        "vision_used": state.get("quota_vision_calls", "indisponivel"),
    }
    return {
        "invocation_id": inv_id,
        "operations_total": len(ledger),
        "operations_current_task": [op for op in ledger if op.get("invocation_id") == inv_id],
        "current_references": current_refs,
        "historical_references": historical_refs,
        "quotas": quotas,
    }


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
    refs = callback_context.state.get(RESEARCH_STATE_KEY) or {}
    investigated = [
        r for r in refs.values()
        if r.get("invocation_id") == inv_id
        and r.get("state") in {"page_accessed", "visually_analyzed"}
    ]
    failed_refs = [
        r for r in refs.values()
        if r.get("invocation_id") == inv_id and r.get("state") == "access_failed"
    ]

    # 1. Metricas percentuais ou monetarias sem evidencia acessada e sem marcador de hipotese
    has_quant_claim = bool(
        re.search(r"\b\d+(?:[.,]\d+)?\s*%", full_text)
        or re.search(r"(?:US\$|R\$)\s*\d+", full_text)
    )
    has_hypothesis_marker = any(
        tok in low
        for tok in (
            "hipotese",
            "hipótese",
            "estimativa",
            "nao verificado",
            "não verificado",
            "inferencia",
            "inferência",
        )
    )
    if has_quant_claim and not investigated and not has_hypothesis_marker:
        warnings.append(
            "[AVISO DE MÉTRICA SEM FONTE] Afirmações quantitativas apresentadas sem "
            "evidência de fonte efetivamente acessada; considere-as hipóteses não verificadas."
        )

    # 2. Pesquisa exigida sem nenhuma referencia efetivamente acessada ou conclusao contraditoria
    claims_complete = any(
        tok in low
        for tok in (
            "investigacao completa",
            "investigação completa",
            "sucesso completo",
            "cumprimento integral",
            "concluido com sucesso",
            "concluído com sucesso",
        )
    )
    honest_partial = any(
        tok in low
        for tok in (
            "parcial",
            "inconclusivo",
            "nao foi possivel",
            "não foi possível",
            "falha de acesso",
            "limitacao",
            "limitação",
        )
    )
    if callback_context.state.get(RESEARCH_REQUIRED_KEY) == inv_id:
        if not investigated and not honest_partial:
            warnings.append(
                "[AVISO DE PESQUISA SEM EVIDÊNCIA] Nenhuma referência externa foi efetivamente "
                "acessada nesta tarefa; resultados de busca isolados não comprovam inspeção."
            )
        elif claims_complete and (not investigated or failed_refs) and not honest_partial:
            warnings.append(
                "[AVISO DE CONCLUSÃO CONTRADITÓRIA] A resposta declara conclusão completa, "
                "mas há referências não acessadas ou com falha nesta tarefa (classificação esperada: PARCIAL)."
            )

    if warnings:
        llm_response.content.parts.append(genai_types.Part(text="\n\n" + "\n".join(warnings)))
        return llm_response
    return None
