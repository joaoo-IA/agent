"""Registro deterministico de referencias de pesquisa e protecao SSRF."""

from __future__ import annotations

import ipaddress
import socket
from datetime import date
from typing import Any, Optional
from urllib.parse import urlparse

from google.adk.tools.tool_context import ToolContext

PREVIEW_PORT_MIN = 8100
PREVIEW_PORT_MAX = 8199
RESEARCH_BUDGET_MAX_QUERIES = 2
RESEARCH_BUDGET_MAX_REFS = 3
RESEARCH_STATE_KEY = "research_references"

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
