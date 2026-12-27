# Registro de Aplicação das Referências (GM-01)

| ID | Referência | Status | Mecanismo / Aplicação no Alpha | Limitação |
|---|---|---|---|---|
| **R01** | ADK Sessions & State (`google-adk 2.16.1`) | **APLICADA** | Isolamento de cotas e `active_project_context` em `tool_context.state` | Persistência entre reinícios pendente (M8) |
| **R02** | ADK Workflow Agents / BaseAgent | **APLICADA** | `AlphaOrchestratorAgent(BaseAgent)` em `agent.py` | Sem LoopAgent nativo ainda |
| **R03** | ADK Evaluation | **ESTUDADA** | Padrão de trajetória e resultado adaptado em `tests/` | Sem suite `adk eval` formal |
| **R04** | Inspect AI | **ESTUDADA** | Separação tarefa/oráculo refletida nos testes offline | Sem dependência instalada |
| **R08** | Anthropic Context & Tool Engineering | **APLICADA** | Progressive disclosure (`skills_loader.py`), perfis dinâmicos de ferramentas | — |
| **R09** | Playwright Python (`1.66.0`) | **APLICADA** | Validação de renderização, `overflowHiddenMasking`, `.hidden`, `failed_resources` | Sem testes de teclado/modal completos (M4) |
| **R29** | Chain-of-Verification (CoVe) | **ESTUDADA** | Base para verificação independente de claims na M5 | Não implementado integralmente |
| **R30** | ADK Safety / SSRF | **APLICADA** | `is_safe_public_url` + `page.route` em `browser_playwright.py` | — |
| **R51** | Google Gemini API (thought-signatures) | **APLICADA** | Remoção de `FunctionCall` sintético; skip de retry em HTTP 400 (`resilience.py`) | Validação real com Gemini pendente |
