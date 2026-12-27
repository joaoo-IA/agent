# Auditoria do Estado Atual vs. GM-01

- **Branch:** `feat/research-intelligence`
- **HEAD:** `bd03eb35c2a64987556ad4935326108811d922a0`
- **Alterações preexistentes preservadas:** `demo_frontend/{app.js,index.html,styles.css}`.

| Área / Requisito | Estado | Arquivo(s) / Evidência | Observação |
|---|---|---|---|
| **M0** Baseline offline | **VALIDADO** | `tests/` (62 passed, 3 deselected no commit `95aad13`) | Testes de integração e Gemini real pendentes |
| **M1** Isolamento de projeto (`active_project_context`) | **PARCIAL** | `runtime_guardrails.py`, `project_write.py`, `project_access.py` | `project_access.py` precisa aceitar `tool_context` em todas as funções públicas |
| **M2** EvidenceRecord/ClaimRecord tipados | **PARCIAL** | `research_registry.py`, `runtime_guardrails.py` | Sem schema unificado completo |
| **M3** Autocorreção real em loop ADK | **IMPLEMENTADO, NÃO VALIDADO** | `agent.py` (`AlphaOrchestratorAgent`), `runtime_guardrails.py` | Testado offline com mock, não validado com Gemini real |
| **M4** Compatibilidade estática e Playwright | **PARCIAL** | `preview_server.py`, `browser_playwright.py` | Detecta `@tailwind` sem CDN, Vite cru, `overflow-x: hidden` e `.hidden` |
| **M5** Pesquisa documental e SSRF | **IMPLEMENTADO, NÃO VALIDADO** | `web_search.py`, `document_reader.py`, `research_registry.py` | `/l/` e `/go/` normalizados; validação real pendente |
| **M6** Raciocínio adaptativo / Decision Record | **AUSENTE** | — | Destinado à M6 |
| **M7** Criatividade aplicada estruturada | **PARCIAL** | `skills/auditoria-frontend/` | Sem workflow Diverge→Ground→Converge |
| **M8** Memória persistente verificável | **AUSENTE** | — | Apenas estado em sessão ADK |
| **M9** Observabilidade e ACB 120 cenários | **AUSENTE** | — | Apenas logs básicos e subconjunto de testes |
