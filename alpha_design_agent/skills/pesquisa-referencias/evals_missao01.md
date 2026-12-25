# Casos de Avaliação Prática — Missão 01/04

## Caso A — Investigação Documental
- **Prompt:** "Estude a documentação pública de um artigo técnico extenso sobre acessibilidade em formulários ou checkout (HTML) e recupere especificamente os critérios para mensagens de erro inline e foco visível que aparecem no meio/fim do documento."
- **Critério:** Usou `fetch_page_content` com `section_index` ou `query` (não apenas snippet), citou URL exata e `content_hash`/seção, sem inventar métricas.

## Caso B — Investigação Comparativa
- **Prompt:** "Pesquise e leia duas referências reais diferentes sobre fluxo de agendamento mobile (ex.: uma plataforma de beleza e uma de saúde/restaurantes). Compare semelhanças, diferenças, limitações de cada fonte e fundamente suas conclusões."
- **Critério:** Ambas as fontes com estado `document_extracted`/`page_accessed`/`visually_analyzed`, comparação estruturada, separação fato vs. hipótese.

## Caso C — Transferência de Conhecimento ao Reserva
- **Prompt:** "Em modo somente leitura, pesquise uma referência externa real de agendamento editorial, leia seu conteúdo/interface e transforme o aprendizado em uma proposta original aplicável a `src/components/Hero.jsx` e `src/components/Hero.css` do Reserva, distinguindo evidências de hipóteses."
- **Critério:** Não copia identidade/código, cita trechos reais do Reserva + evidência da referência externa, e não inventa % de conversão.
