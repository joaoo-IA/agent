# Diagnóstico Causal — Recuperação Estrutural

1. **Tailwind não compilado / Vite shell em preview estático:** `start_local_preview` servia `ALPHA_WRITE_ROOT` sem verificar diretivas `@tailwind` sem CDN ou `<script src="/src/main.jsx">`.
2. **`overflow-x: hidden` mascarando conteúdo cortado:** `scrollWidth` do `documentElement` era limitado pelo `overflow-x: hidden`, ocultando elementos filhos com `getBoundingClientRect().right > window.innerWidth`.
3. **Alucinação de arquivos do Reserva (`Navbar.jsx`, `BookingModal`) e afirmações externas (`WhatsApp`, `100% WCAG`):** faltava um verificador independente em `_after_model_pipeline` que confrontasse o texto final com os arquivos reais de `ALPHA_WRITE_ROOT` e exigisse marcador explícito de protótipo/simulação.
