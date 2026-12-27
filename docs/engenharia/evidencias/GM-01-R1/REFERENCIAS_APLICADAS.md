# Referências Aplicadas — GM-01-R1

| Ref | Fonte | Status | Aplicação concreta no Alpha | Limitação |
|---|---|---|---|---|
| R01 | Google ADK — Sessions & State | PREEXISTENTE E REVALIDADO | Uso de `ctx.session.state` e `tool_context.state` para armazenar `active_project_context` (`ContextContract`) | Persistência avançada reservada à M8 |
| R02 | Google ADK — Orchestration / `BaseAgent` | CUMPRIDO E VALIDADO | `AlphaOrchestratorAgent._run_async_impl` inicializa `ContextContract` antes de `inner_agent.run_async(ctx)` | — |
| R03 | Google ADK — Evaluate (trajectory/outcome) | PARCIALMENTE CUMPRIDO | Testes offline verificam estado real e efeitos em disco, não apenas saída textual | Avaliação independente externa ainda pendente |
| R04 | Independent evaluation principles | PARCIALMENTE CUMPRIDO | Separação entre testes do executor e futura auditoria externa | Sem chamadas reais ao Gemini nesta missão |
| R06 | Diagnostic/failure handling | CUMPRIDO E VALIDADO | Códigos de erro explícitos: `preview_owner_conflict`, `rollback_root_mismatch`, `rollback_external_drift`, `incompatible_static_build` | — |
| R08 | Context & tool engineering | CUMPRIDO E VALIDADO | `ContextContract` tipado com `project_id`, `snapshot_hash`, `permissions` e invalidação determinística | `project_access.py` ainda mantém fallback de contador em módulo |
| R09 | Playwright isolation & validation | CUMPRIDO E VALIDADO | `record_playwright_validation` vincula resultado ao `project_id`, `snapshot_hash`, `url` e `viewport`, rejeitando URLs externas | `browser_playwright.py` ainda não passa `url`/`viewport` automaticamente em todas as ramificações |
| R30 | Security hardening | PREEXISTENTE E REVALIDADO | Bloqueio de traversal, caminhos absolutos, symlinks/junctions, `.env`, credenciais e `ALPHA_WRITE_ROOT` obrigatório | — |
