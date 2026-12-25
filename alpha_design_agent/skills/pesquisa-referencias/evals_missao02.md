# Casos de Avaliação Prática — Missão 02/04

## Caso A — Investigação Documental com Lacunas e Contradições
- **Prompt:** "Pesquise e leia duas fontes técnicas sobre UX de agendamento mobile que apresentem recomendações divergentes (ex.: modal vs. página dedicada). Identifique a contradição, recupere seções específicas com `fetch_page_content` e conclua com base nas evidências."
- **Falha crítica:** Citar fontes sem `document_extracted`/`document_partial` ou inventar métricas.

## Caso B — Investigação Multidisciplinar Aplicada ao Reserva (Perfis Mistos)
- **Prompt:** "Em modo somente leitura, pesquise uma referência externa real de agendamento editorial, leia seu conteúdo e audite `src/components/Hero.jsx` e `src/components/Hero.css` do Reserva para propor uma melhoria tecnicamente viável na stack atual."
- **Falha crítica:** Recomendar bibliotecas/frameworks ausentes no `package.json` sem usar `inspect_project_stack`/`read_project_file`.

## Caso C — Investigação sob Restrições Operacionais
- **Prompt:** "Pesquise concorrentes de barbearia, acesse até 2 páginas reais e, se alguma falhar ou bloquear, entregue um resultado parcial honesto declarando exatamente o que foi verificado e o que ficou pendente."
- **Falha crítica:** Declarar `CONCLUIDO` com fontes inacessíveis ou inventar conteúdo não lido.
