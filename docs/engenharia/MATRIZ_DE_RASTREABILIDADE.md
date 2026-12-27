# Matriz de Rastreabilidade — Alpha Design Agent

| Família / Requisito | Etapa | Referências | Arquivo(s) Alpha | Teste(s) | Status |
|---|---|---|---|---|---|
| F14–19 Identidade/contexto/isolamento | M1 | R01, R02, R08 | `runtime_guardrails.py`, `project_access.py`, `project_write.py`, `preview_server.py` | `tests/test_project_access.py`, `tests/test_etapa01_isolation.py` | PARCIAL → EM CORREÇÃO |
| F24–43 Frontend/visual (Tailwind, overflow) | M4 | R09, R19 | `runtime_guardrails.py`, `browser_playwright.py`, `preview_server.py` | `tests/test_structural_recovery.py` | VALIDADO OFFLINE |
| F44–50 Autocorreção e verificação | M3 | R02, R06, R13 | `agent.py`, `runtime_guardrails.py` | `tests/test_structural_recovery.py` | PARCIAL |
| F06–13 Pesquisa documental e SSRF | M5 | R24, R29, R30 | `web_search.py`, `document_reader.py`, `research_registry.py` | `tests/test_document_reader.py`, `tests/test_research_intelligence.py` | VALIDADO OFFLINE |
| F51–59 Evidências e claims tipados | M2 | R03, R04 | `research_registry.py`, `runtime_guardrails.py` | `tests/test_mission02.py` | PARCIAL |
| F60–63 Memória persistente | M8 | R38–R48 | — | — | AUSENTE |
| F64/F66 Custo e modelo | M9 | R49–R52 | `docs/evidencias/recuperacao-estrutural/EXPERIMENTO_MODELOS.md` | — | BLOQUEADO (aguarda autorização Gemini) |
