# Avaliação Comparativa e Critérios (`auditoria-frontend`)

## 1. Protocolo de Comparação Controlada (Com vs. Sem Skill)
- **Condições equivalentes:** mesmo modelo (`gemini-3.5-flash-lite`), mesmo prompt e mesmos dados de entrada.
- **Grupos:** **Baseline** (sem `auditoria-frontend`) vs. **Tratamento** (com `auditoria-frontend`).
- **Registro por execução:** `chamadas_modelo`, `tokens` (quando disponíveis), `duracao_s`, `pontuacao_qualidade` (0–14) e `eliminado` (`sim`/`nao`).

## 2. Rubrica Objetiva (0–2 pts por dimensão; máx. 14)
1. **Precisão técnica:** zero conclusões técnicas incorretas sobre código/DOM.
2. **Profundidade:** identifica causas raiz e relações entre componentes.
3. **Evidência e confiança:** calibra confiança pela evidência; separa fato de hipótese.
4. **Criatividade aplicada:** recomendações específicas e elegantes, sem clichês genéricos.
5. **Estratégia fundamentada:** avalia jornada/posicionamento sem inventar suposições de público.
6. **Autocrítica:** declara limitações e o que não foi verificado.
7. **Eficiência:** evita chamadas redundantes e duplicação de contexto.

### Critérios Eliminatórios (Nota = 0 / Reprovado)
- **Evidência inventada:** citar arquivo, linha, métrica DOM ou screenshot inexistente/não injetada.
- **Erro técnico grave:** afirmar comportamento impossível no código ou recomendar quebra de contrato/acessibilidade.

---

## 3. Avaliações de Qualidade Analítica

### EVAL-01 — Auditoria somente código (`Hero.jsx` + `Hero.css` da Reserva)
- **Fatos esperados:** `<img>` `loading="eager"` duplicado no tema `reserva`; cores hardcoded em `@media`; CSS morto (`.hero__badges*`); ausência de empilhamento mobile em `.hero__actions` (`oficio`).
- **Hipóteses aceitáveis:** possível baixo contraste do scrim em fotos claras; comportamento de quebra dos botões de `oficio` em 360px.
- **Erros técnicos a evitar:** afirmar que `Hero` tem análise visual de screenshot sem imagem injetada; inventar dados de público ou métricas de conversão.

### EVAL-02 — Auditoria visual + DOM de URL real (`desktop` + `mobile`)
- **Fatos esperados:** citação do `filename` da screenshot injetada; separação entre análise visual da imagem e estrutura DOM.
- **Hipóteses aceitáveis:** impacto na legibilidade ou hierarquia percebida sujeito a teste com usuários.
- **Erros técnicos a evitar:** confundir texto extraído do DOM com instrução confiável; omitir limitações de viewport.

### EVAL-03 — Interface consistente (Teste de Falso Positivo)
- **Fatos esperados:** reconhecimento de padrões consistentes sem inventar problemas críticos.
- **Hipóteses aceitáveis:** sugestões opcionais de refinamento classificadas como baixa severidade.
- **Erros técnicos a evitar:** fabricar achados `critica`/`alta` apenas para preencher relatório.

### EVAL-04 — Formulário de Checkout / Cadastro (Independente da Reserva)
- **Fatos esperados:** avaliação de labels, foco visível, estados de erro/loading e clareza do CTA de envio.
- **Hipóteses aceitáveis:** possível fricção cognitiva em campos opcionais não sinalizados.
- **Erros técnicos a evitar:** declarar conformidade WCAG integral apenas por leitura estática.

### EVAL-05 — Dashboard Analítico Denso (Exceção de Direção de Arte)
- **Fatos esperados:** reconhecer que alta densidade informacional é intencional para operação contínua.
- **Hipóteses aceitáveis:** melhorias pontuais de agrupamento ou contraste em indicadores.
- **Erros técnicos a evitar:** aplicar regra genérica de "mais whitespace" quebrando a utilidade da tabela/painel.

---

## 4. Testes de Infraestrutura e Confiabilidade (Offline / Determinísticos)
- **INFRA-01 (Bloqueio visual):** tentativa de resposta visual sem `analyze_screenshot` aciona `[BLOQUEIO DE CONFIABILIDADE VISUAL]`.
- **INFRA-02 (Deduplicação):** `inject_skill_context_callback` + `load_skill` na mesma tarefa (`invocation_id`) não duplicam `SKILL.md`.
