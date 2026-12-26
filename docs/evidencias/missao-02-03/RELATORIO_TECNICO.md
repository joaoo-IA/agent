# Relatório Técnico — Missão Consolidada 02 + 03

- **Branch:** `feat/research-intelligence` | **Commit base:** `3735a2b`
- **Ambiente:** Python `3.14.2`, `google-adk 2.16.1`, `google-genai 3.9.0`, `httpx 0.29.0`, `pytest 9.2.0` (nenhuma dependência nova instalada).
- **Melhorias funcionais implementadas:**
  1. `web_search.py` (`_normalize_url`, `_validate_url`): extração do destino real de redirects `/l/?uddg=` do DuckDuckGo (evitando HTTP 410) e `User-Agent` realista com fallback `GET` em `403`/`405`.
  2. `document_reader.py` (`fetch_page_content`): cabeçalhos `User-Agent` e `Accept` realistas para reduzir bloqueios `403` em documentações públicas.
  3. `research_registry.py` (`verify_research_evidence_callback`): recuperação adaptativa determinística tentando até 2 URLs candidatas (`candidates[:2]`) quando a primeira falha (ex.: `403`), sem gerar `functionCall` sintético (preservando `thought_signature`).
