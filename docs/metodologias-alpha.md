# Matriz de Aproveitamento Metodológico — Alpha Design Agent

> **Nota:** Este documento é referência de engenharia (não carregado no system prompt).
> **Fontes consultadas:**
> 1. `alpha_design_agent/Agente_Antigravity_Documento_Mestre.md` (AP-001–019)
> 2. `docs/Da_Resposta_Generica_a_Competencia_Verificavel.md` (v1.0, 24/12/2026)
> 3. `docs/AP-021A_Engenharia_IA_Alpha_Design_Agent.md` (25/12/2026)

| ID | Princípio Estudado | Estado Atual | Implementação / Evidência | Limitações / Decisão |
|---|---|---|---|---|
| **AP-001** | Cache, latência e qualidade | **IMPLEMENTADO** | Cache de busca (`web_search.py`) e cache documental (`document_reader.py`) | Sem alertas de latência em produção |
| **AP-002** | Separação identidade, ferramentas, conhecimento, memória | **IMPLEMENTADO** | `agent.py`, `tools/`, `skills/`, `tool_context.state` | Memória apenas por sessão |
| **AP-003** | Tarefas pequenas, TDD e revisão | **IMPLEMENTADO** | Suíte offline `pytest` (50+ testes) | Evals reais com Gemini pendentes |
| **AP-004** | Revisão complementar independente | **PROGRAMADO** | Preparado para Missão 03 (Evaluator-Optimizer) | Não implementado ainda |
| **AP-005** | Skill com processo, exemplos e prova | **IMPLEMENTADO** | `auditoria-frontend` e `pesquisa-referencias` | Qualidade real depende de teste prático |
| **AP-006** | Canais externos (WhatsApp/webhooks) | **ADIADO** | Fora do escopo frontend | Sem demanda atual |
| **AP-007** | Conhecer código, Git e feedback visual | **IMPLEMENTADO** | `project_access.py`, `browser_playwright.py`, `vision_analysis.py` | — |
| **AP-008** | Melhoria contínua por resultados reais | **PARCIAL** | `evals_missao01.md` e `evals_missao02.md` | Execução prática com Gemini pendente |
| **AP-009** | Tokens, modelos e avaliação | **PARCIAL** | `ResilientGeminiLlm` + casos de eval | Sem dashboard de custo |
| **AP-010** | Orçamento e coordenação multiagente | **ADIADO** | Agente único por padrão (KISS) | Multiagente só se necessário |
| **AP-011** | Pensar, simplificar, alterar pontualmente, verificar | **IMPLEMENTADO** | Blocos pequenos + testes direcionados | — |
| **AP-012** | Critérios de aceitação e guardrails | **IMPLEMENTADO** | `verify_visual_evidence_callback`, `verify_research_evidence_callback` | Validação estrutural, não semântica |
| **AP-013** | Padrões de orquestração | **IMPLEMENTADO** | Routing de perfis (`apply_tool_profile_callback`) + loop autônomo | Sem multiagente |
| **AP-014** | Inbox, timers, memória persistente, outbox | **ADIADO** | Sistema sob demanda não requer always-on | Complexidade desnecessária agora |
| **AP-015** | Workflows e validação determinística | **IMPLEMENTADO** | `investigation_state.py`, `research_registry.py`, SSRF guard | — |
| **AP-016** | KISS e contexto enxuto | **IMPLEMENTADO** | Prompt enxuto + progressive disclosure (`load_skill`, `load_knowledge`) | — |
| **AP-017** | Estrutura antes de autonomia | **IMPLEMENTADO** | `ALPHA_WORKSPACE_ROOT` / `ALPHA_WRITE_ROOT` | — |
| **AP-018** | Prompt, contexto, harness, loops | **IMPLEMENTADO** | `_before_model_pipeline` e `_after_model_pipeline` | — |
| **AP-019** | Observabilidade e produção | **PARCIAL** | Logging + `quota_used`/`quota_remaining` | Sem telemetria externa |
