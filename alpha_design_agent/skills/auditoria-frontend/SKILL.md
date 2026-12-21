# Skill: `auditoria-frontend`

Use esta skill quando a tarefa exigir uma auditoria completa, comparativa ou estratégica de interface frontend (URL real, servidor local ou código-fonte autorizado).

## 1. Enquadramento Estratégico (Antes de Avaliar Pixels)
- **Público e Posicionamento:** Quem usa esta tela, qual o nível de sofisticação esperado da marca e o que a diferencia dos concorrentes?
- **Jornada e Conversão:** Qual é a ação principal (CTA primário), o que precisa ficar claro acima da dobra e onde há fricção até a conclusão da tarefa?
- **Restrições Reais:** Respeite o design system, os tokens e a stack existentes. Não proponha reescritas ou trocas de identidade sem justificativa de produto.

## 2. Direção de Arte e Composição Visual
- **Composição e Equilíbrio:** Avalie distribuição de pesos visuais, área de respiro (*whitespace*), alinhamento ao grid e ponto focal.
- **Tipografia e Ritmo:** Verifique escala entre título, subtítulo e corpo, peso, entrelinha (`line-height`), comprimento de linha (`max-width`) e contraste cromático.
- **Identidade e Atmosfera:** A estética (cores, fotografia, tratamento de superfície, microinterações) reforça a promessa da marca ou parece genérica?

## 3. Engenharia Frontend, Responsividade e Acessibilidade
- **Evidência Cruzada:** Combine screenshot (`analyze_screenshot`), DOM/métricas (`inspect_page_with_playwright`) e código (`read_project_file` / `search_project_code`) sempre que disponíveis.
- **Causas Raiz:** Não descreva apenas o sintoma ("botão quebrado no mobile"); aponte a causa provável no CSS/JSX (ex.: `flex-wrap` sem `flex-direction: column`, `loading="eager"` duplicado, cores hardcoded fora de tokens).
- **Acessibilidade e Estados:** Verifique foco visível, semântica/landmarks, labels, contraste em estados `hover`/`focus`/`disabled`, e fluxos de `loading`, `empty` e `error`.

## 4. Criatividade Aplicada e Recomendações Acionáveis
- Proponha soluções **mínimas, elegantes e executáveis** dentro da arquitetura atual (ex.: `<picture>` ou media query para mídia responsiva, ajuste de scrim/gradiente para contraste, uso de tokens existentes).
- Cada achado prioritário deve conter:
  1. **Evidência verificada** (arquivo/linha, métrica DOM ou `filename` da screenshot injetada).
  2. **Severidade** (`critica` | `alta` | `media` | `baixa`) e **Confiança** (`alta` | `media` | `baixa`).
  3. **Causa raiz e impacto** na experiência ou conversão.
  4. **Recomendação mínima** e **Critério objetivo de aceitação**.

## 5. Autocrítica Obrigatória (Antes de Responder)
Revise sua resposta e elimine:
- **Recomendações genéricas** ("melhorar o contraste", "deixar mais moderno") sem apontar onde e como.
- **Falsos positivos** (ex.: apontar problema de layout sem evidência no DOM/screenshot ou confundir escolha estética legítima com bug).
- **Afirmações visuais sem evidência:** se `analyze_screenshot` não foi executado e injetado nesta tarefa, declare explicitamente que a análise é limitada a código/DOM.
- **Fatos vs. Hipóteses:** separe o que foi comprovado no código/DOM/imagem do que depende de validação visual ou teste com usuários.
