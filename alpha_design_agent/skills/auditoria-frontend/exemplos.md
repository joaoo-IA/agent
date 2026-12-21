# Exemplos de Referência (`auditoria-frontend`)

## 1. Direção de Arte e Hierarquia Visual
- **Bom:** "Na screenshot `hero_desktop.png` e em `Hero.css:262-285`, o scrim lateral inicia em `rgba(250, 248, 244, 0.44)`. Em fotos com áreas claras à esquerda, o contraste do subtítulo pode cair abaixo de 4.5:1 (hipótese visual a confirmar). **Recomendação:** elevar o stop inicial do gradiente para `0.72` usando token de superfície. **Aceitação:** contraste >= 4.5:1 medido sobre a imagem."
- **Ruim:** "O hero está bonito, mas as cores poderiam ser mais vibrantes para chamar atenção." *(Genérico, preferência estética sem evidência nem critério).*

## 2. UX Estratégica e Jornada de Conversão
- **Bom:** "Em `Hero.jsx:142-158`, o CTA primário (`Agendar horário`) e o secundário (`Conhecer serviços`) compartilham o mesmo peso visual no mobile caso o contraste do botão secundário seja alto. **Impacto:** dilui a ação principal de conversão acima da dobra. **Recomendação:** manter `Agendar horário` com preenchimento sólido e `Conhecer serviços` como ação terciária/outline discreta."
- **Ruim:** "Coloque mais botões de agendamento na página para aumentar a conversão." *(Sem evidência e sem considerar poluição visual).*

## 3. Engenharia Frontend e Responsividade
- **Bom:** "Comprovado no código (`Hero.jsx:51-61` e `161-168`): o tema `reserva` renderiza duas tags `<img>` com `loading="eager"` para a mesma URL, ocultando uma via `display: none`. **Impacto:** desperdício de banda e degradação de LCP em mobile. **Recomendação:** unificar em `<picture>` ou carregamento condicional."
- **Ruim:** "O site parece lento no mobile, otimize as imagens." *(Não aponta a causa raiz no código).*

## 4. Falso Positivo Evitado
- **Bom:** "Em `Hero.css:561-570`, `.hero__visual` usa `order: -1` no tema `oficio` em `<= 860px`, mas `.hero__visual--reserva` usa `order: 0`. Isso é intencional para priorizar o texto/CTA no tema claro antes da foto. Não reportar como bug de ordenação."
- **Ruim:** "Bug: a ordem dos elementos muda entre os temas no mobile." *(Falso positivo por não entender a intenção de produto).*
