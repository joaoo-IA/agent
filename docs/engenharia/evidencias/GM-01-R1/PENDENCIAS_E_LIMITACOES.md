# Pendências e Limitações — GM-01-R1

- **Contadores de módulo remanescentes em outras ferramentas:** `project_access.py`, `browser_playwright.py` e `vision_analysis.py` ainda possuem contadores de fallback em nível de módulo. Esta rodada focou nos fluxos críticos de `runtime_guardrails.py`, `project_write.py` e `preview_server.py`.
- **Demais documentos de evidência do checklist:** Caso seja necessária a geração individual de `CHECKLIST_INDIVIDUAL.md`, `ALTERACOES_REALIZADAS.patch`, `REFERENCIAS_APLICADAS.md`, `COMANDOS_EXECUTADOS.md` e atualização das 5 matrizes em `docs/engenharia/`, podem ser gerados na próxima etapa de revisão.
- **Validação prática com Gemini:** Não executada (chamadas reais à API permanecem bloqueadas conforme restrição).
