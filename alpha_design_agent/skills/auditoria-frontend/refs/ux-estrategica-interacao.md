# UX Estratégica e Design de Interação

> **Nota de uso:** Não invente dados sobre o público ou comportamento do consumidor. Baseie-se apenas no que está explícito no produto, no código ou na solicitação.

## 1. Jornada e Clareza da Ação Principal
- **Princípio:** O usuário deve identificar em segundos o que o produto oferece e qual é o próximo passo principal.
- **Condição de aplicação:** Páginas de aquisição, agendamento e onboarding.
- **Exceção:** Páginas institucionais ou editoriais puras podem priorizar leitura antes da conversão.
- **Exemplo / Contraexemplo:**
  - *Bom:* Diferenciar visualmente o CTA primário (preenchimento sólido) do secundário (outline/ghost) para evitar competição de atenção.
  - *Ruim:* Propor adicionar mais botões repetidos sem evidência de necessidade.

## 2. Design de Interação e Estados
- **Princípio:** Controles interativos precisam comunicar estado (`hover`, `focus-visible`, `active`, `disabled`, `loading`) e retorno claro após ações.
- **Exceção:** Em dispositivos touch, `:hover` não substitui feedback de toque (`:active`) nem foco de teclado (`:focus-visible`).
