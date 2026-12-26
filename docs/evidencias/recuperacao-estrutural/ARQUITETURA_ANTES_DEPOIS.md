# Arquitetura Antes e Depois — Recuperação Estrutural

- **Antes (`b4d8398`):** `start_local_preview` abria porta sem checar compatibilidade; `browser_playwright.py` não detectava `overflow-x: hidden` mascarando cortes nem recursos `>= 400`; `_after_model_pipeline` não validava identidade de arquivos citados nem afirmações externas simuladas.
- **Depois:** `start_local_preview` executa `check_static_frontend_compatibility`; `browser_playwright.py` detecta `overflowHiddenMasking` via `getBoundingClientRect()` e `failed_resources`; `_after_model_pipeline` executa `verify_delivery_claims_callback` bloqueando alucinação de arquivos e operações externas não marcadas como protótipo.
