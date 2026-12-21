# Engenharia Frontend e Confiabilidade Técnica

> **Regra de cautela:** Nunca classifique automaticamente um padrão como defeito sem verificar o contexto do projeto.

## 1. Mídia e Performance
- **O que observar:** Múltiplas tags `<img>` com `loading="eager"` para a mesma URL onde apenas uma é exibida por breakpoint.
- **Exceção:** Se uma imagem estiver em `display: none` por necessidade específica de transição ou pré-carregamento intencional, confirme antes de classificar como bug.

## 2. CSS, Tokens e Manutenção
- **O que observar:** Seletores sem correspondência no JSX/HTML local, cores literais em `@media`, ou `calc()` com variáveis CSS.
- **Exceção obrigatória:**
  - Classes aparentemente não usadas podem ser aplicadas dinamicamente por CMS, wrappers externos ou outros componentes.
  - Cores hardcoded podem ser ajustes pontuais intencionais de contraste sobre fotografia.
  - Variáveis CSS como `--container-padding` podem estar definidas em `index.css` / `:root` fora do arquivo lido; só reporte ausência se verificada no escopo global.

## 3. Responsividade e Acessibilidade
- **O que observar:** Alvos de toque (`>= 44x44px` em mobile), foco visível, `aria-label` e comportamento de `flex-wrap` em `360px`.
- **Economia de contexto:** Leia arquivos relacionados em paralelo na mesma rodada e use `start_line`/`end_line` em arquivos extensos.
