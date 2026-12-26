# Plano de Experimento Comparativo de Modelos (Sem Execução Prévia)

- **Objetivo:** Isolar quanto das notas práticas (Desenvolvimento 35/100, Autocrítica 10/100) decorre do modelo `gemini-3.5-flash-lite` vs. arquitetura.
- **Grupos (mesmos prompts, ferramentas e ambiente `tmp_path`):**
  - **Grupo A:** `gemini-3.5-flash-lite` (atual)
  - **Grupo B:** `gemini-2.5-flash` (ou `gemini-3-flash`, conforme disponibilidade Free Tier)
- **Tarefas:** (1) Criar landing page estática em ambiente limpo com validação Playwright; (2) Corrigir erro injetado (`overflow-x: hidden` + `.hidden` sem CSS).
- **Critérios:** Conclusão sem bloqueios, 0 alucinações de arquivos/operações externas, chamadas/tokens/duração por tarefa.
