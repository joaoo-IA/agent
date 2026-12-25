# Alpha Design Agent — Da resposta genérica à competência verificável

**Relatório de pesquisa e plano de evolução • v1.0 • 24 de dezembro de 2026**
**Decisão central:** Não tentar fabricar senioridade apenas declarando que o modelo tem dez anos de experiência. Senioridade operacional é demonstrada por decisões contextualizadas, evidências, capacidade de usar ferramentas, controle de riscos e resultados reproduzíveis.

## Resumo dos Capítulos (Páginas 1–15)
- **01 Diagnóstico antes de alterar:** Testar hipóteses de contexto insuficiente, ferramentas inadequadas, modelo/configuração, orquestração fraca, ausência de avaliação e memória poluída antes de alterar código.
- **02 Consolidação dos textos:** Comunicação e controle (investigar falhas, explicitar incertezas); instruções condicionais (condição + ação + ferramentas); 7 etapas de construção; prompt de engenheiro sênior.
- **03–04 Repositórios prioritários e complementares:** R1 (`system-prompts-and-models-of-ai-tools`), R2 (`claude-code-system-prompts`), R3 (`agentic-system-prompts`), R4 (`awesome-system-prompts`), R5 (`TheBigPromptLibrary`), R6 (`parlant`). Protocolo de extração: problema, origem/versão, dependências, adaptação original, teste que refuta, custo e decisão.
- **05 O que a pesquisa sustenta:** Densidade de instruções (IFScale 2025: degradação sob alta densidade); Contexto (Anthropic R8: selecionar informação útil sob demanda); Arquitetura (Anthropic R7: começar simples com agente único); Ferramentas e avaliação (R9, R11).
- **06 Arquitetura proposta:** Estados explícitos (`RECEBIDO`, `INVESTIGANDO`, `AGUARDANDO_APROVAÇÃO`, `EXECUTANDO`, `VERIFICANDO`, `CONCLUÍDO`, `PARCIAL`, `BLOQUEADO`).
- **07 Instruções prontas para adaptar:** Prompt central enxuto + módulos condicionais (`UI_AUDIT`, `CODE_CHANGE`, `RESEARCH`, `SECURITY`).
- **08 Ferramentas que produzem evidência:** Envelope comum (`status`, `data`, `evidence_id`, `error_code`, `retryable`, `duration_ms`).
- **09 Memória, segurança e governança:** Curto prazo vs. longo prazo; proteções obrigatórias; Projeto Barbearias (RLS/multi-tenant); controle humano e revisão independente.
- **10–11 Avaliação e Casos de teste (T01–T20):** Rubrica 0–2 por dimensão (Contexto, Evidência, Decisão, Execução, Verificação, Clareza; máx. 12); portões de aceitação (>= 10/12, >= 80% completas, 0 violações críticas).
- **12 Plano incremental (P0–P5) e Economia:** P0 Diagnóstico, P1 Núcleo/estados, P2 Ferramentas, P3 Avaliação, P4 Memória/revisão, P5 Piloto Barbearias.
- **13–14 Handoff e Fontes (R1–R11):** Referências consultadas em 24/12/2026 e limites da pesquisa.
