"""Ferramenta de pesquisa web independente da API Gemini (via DuckDuckGo/ddgs)."""

from __future__ import annotations

import logging
from typing import Any, Optional
from urllib.parse import parse_qs, unquote, urlparse

import httpx
from ddgs import DDGS
from google.adk.tools.tool_context import ToolContext

from .research_registry import (
    auto_register_search_results,
    consume_session_quota,
    is_safe_public_url,
)

logger = logging.getLogger("alpha_design_agent.web_search")

MAX_SEARCH_CALLS_PER_SESSION = 6
_search_call_count = 0
_search_cache: dict[str, dict[str, Any]] = {}


def reset_search_state() -> None:
    """Reseta contador e cache de pesquisa (util em testes)."""
    global _search_call_count
    _search_call_count = 0
    _search_cache.clear()


def _normalize_url(url: str) -> str:
    """Normaliza URLs relativas e extrai destino real de redirects /l/?uddg= do DuckDuckGo."""
    if url.startswith("//"):
        url = f"https:{url}"
    elif url.startswith("/"):
        url = f"https://duckduckgo.com{url}"
    parsed = urlparse(url)
    if "duckduckgo.com" in parsed.netloc.lower() and (
        parsed.path.startswith("/l/") or parsed.path.startswith("/go/")
    ):
        uddg = parse_qs(parsed.query).get("uddg")
        if uddg and uddg[0]:
            return unquote(uddg[0])
    return url


def _validate_url(url: str, timeout: float = 4.0) -> bool:
    """Verifica rapidamente se a URL e publica, segura e responde (HTTP < 400)."""
    safe, _ = is_safe_public_url(url, allow_local_preview=False)
    if not safe:
        return False
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AlphaDesignAgent/1.0"}
    try:
        with httpx.Client(timeout=timeout, follow_redirects=True, headers=headers) as client:
            resp = client.head(url)
            if resp.status_code in (403, 405):
                resp = client.get(url)
            final_safe, _ = is_safe_public_url(str(resp.url), allow_local_preview=False)
            return final_safe and resp.status_code < 400
    except Exception:
        return False


def search_web_references(
    query: str,
    max_results: int = 5,
    validate_urls: bool = True,
    tool_context: Optional[ToolContext] = None,
) -> dict[str, Any]:
    """Pesquisa referencias reais na internet (UI/UX, sites, docs, concorrentes).

    Args:
        query: Termo de busca objetivo.
        max_results: Quantidade maxima de resultados (1 a 10).
        validate_urls: Se True, valida se os links respondem antes de retornar.
    """
    clean_query = query.strip()
    if not clean_query:
        return {"status": "error", "message": "A consulta de pesquisa nao pode ser vazia."}

    cache_key = f"{clean_query.lower()}::{max_results}::{validate_urls}"
    if cache_key in _search_cache:
        cached = dict(_search_cache[cache_key])
        cached["cached"] = True
        return cached

    global _search_call_count
    if tool_context is None:
        _search_call_count += 1
    allowed, used, remaining = consume_session_quota(
        tool_context, "quota_search_calls", MAX_SEARCH_CALLS_PER_SESSION, _search_call_count
    )
    if not allowed:
        return {
            "status": "error",
            "message": f"Limite de {MAX_SEARCH_CALLS_PER_SESSION} pesquisas por sessao atingido.",
            "quota_used": used,
            "quota_remaining": 0,
            "results": [],
        }

    limit = max(1, min(int(max_results), 10))
    try:
        raw_results = list(DDGS().text(clean_query, max_results=limit * 2))
    except Exception as exc:
        logger.warning("Erro na pesquisa web para '%s': %s", clean_query, exc)
        return {
            "status": "error",
            "message": f"Falha ao consultar mecanismo de busca: {exc}",
            "results": [],
        }

    formatted: list[dict[str, Any]] = []
    seen_domains: set[str] = set()
    for item in raw_results:
        url = _normalize_url(str(item.get("href", "")).strip())
        domain = urlparse(url).netloc.lower().removeprefix("www.")
        if domain and domain in seen_domains:
            continue
        if domain:
            seen_domains.add(domain)

        is_valid = _validate_url(url) if validate_urls else None
        formatted.append(
            {
                "title": str(item.get("title", "")).strip(),
                "url": url,
                "snippet": str(item.get("body", "")).strip(),
                "source": "duckduckgo",
                "url_valid": is_valid,
            }
        )
        if len(formatted) >= limit:
            break

    result = {
        "status": "success",
        "query": clean_query,
        "count": len(formatted),
        "quota_used": used,
        "quota_remaining": remaining,
        "results": formatted,
    }
    _search_cache[cache_key] = result
    auto_register_search_results(formatted, tool_context)
    return result
