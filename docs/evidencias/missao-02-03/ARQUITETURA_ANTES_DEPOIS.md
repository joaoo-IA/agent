# Arquitetura Antes e Depois (Missão Consolidada 02 + 03)

## A. Arquitetura Anterior (`3735a2b`)
`search_web_references` (retornava `/l/?uddg=` -> 410) -> `verify_research_evidence_callback` tentava apenas `candidates[0]` -> se 403, encerrava como `PARCIAL` imediatamente.

## B. Arquitetura Resultante
`search_web_references` (`_normalize_url` extrai destino real, `_validate_url` com `User-Agent` + fallback `403/405`) -> `fetch_page_content` (headers realistas) -> `verify_research_evidence_callback` tenta até `candidates[:2]` deterministicamente (sem `functionCall` sintético) -> `CONCLUIDO` se sucesso, `PARCIAL` se todas falharem.
