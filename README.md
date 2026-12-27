# Alpha Design Agent

> **Referência central de engenharia:** consulte [`docs/engenharia/ALPHA_GUIA_MESTRE.md`](docs/engenharia/ALPHA_GUIA_MESTRE.md) (GM-01) e os documentos de acompanhamento em `docs/engenharia/`.

Agente autônomo especializado em frontend, UI/UX e direção de design digital, construído com **Python**, **Google ADK**, **Gemini API**, **DuckDuckGo (`ddgs`)** e **Playwright**.

## Estrutura do Projeto

```text
designeragente/
├── alpha_design_agent/
│   ├── __init__.py                 # Exporta root_agent para o ADK
│   ├── agent.py                    # Agente principal, planejamento e ferramentas
│   ├── config.py                   # Configuração modular e fábrica de modelo
│   ├── resilience.py               # Retry exponencial + jitter, timeout e fallback
│   └── tools/
│       ├── __init__.py
│       ├── web_search.py           # Pesquisa web gratuita (ddgs + validação URL)
│       ├── browser_playwright.py   # Navegação, métricas de layout e screenshots
│       ├── project_access.py       # Acesso seguro (somente leitura) a projetos frontend
│       ├── project_write.py        # Edição controlada, diff, autocorreção (<=2) e rollback
│       ├── preview_server.py       # Servidor HTTP local seguro (127.0.0.1:8100-8199)
│       └── research_registry.py    # Rastreabilidade de referências e proteção SSRF
├── demo_frontend/                  # Projeto frontend descartável para demonstração integrada
├── tests/
│   ├── test_agent.py               # Testes simulados (offline) e reais (integration)
│   ├── test_project_access.py      # Testes de segurança e acesso a projetos frontend
│   └── test_controlled_dev.py      # Testes de edição controlada, rollback e preview local
├── .env.example                    # Modelo de variáveis de ambiente
├── .gitignore                      # Protege .env, .venv, artifacts e caches
├── pyproject.toml                  # Configuração pytest
├── start_web.ps1                   # Script para iniciar a interface web do ADK
└── README.md
```

## Configuração do Ambiente

1. **Criar e ativar o ambiente virtual (Python 3.14.2):**
   ```powershell
   & "C:\Users\Acer\AppData\Local\Python\pythoncore-3.14-64\python.exe" -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```

2. **Instalar dependências e Chromium:**
   ```powershell
   pip install google-adk python-dotenv pytest ddgs playwright
   playwright install chromium
   ```

3. **Configurar a chave da API (Free Tier):**
   - Copie `.env.example` para `.env` na raiz do projeto (nunca versione `.env`).
   - Preencha `GOOGLE_API_KEY` com sua chave do [Google AI Studio](https://aistudio.google.com/apikey).

## Estabilidade, Pesquisa e Navegação

- **Modelo principal e fallback:** `gemini-3.5-flash-lite` com fallback automático para `gemini-3.1-flash-lite` (ambos multimodais, 1M tokens de contexto).
- **Recuperação automática:** Retry com backoff exponencial + jitter (até 3 tentativas por modelo), timeout por chamada (45s), tratamento específico de erros `429`, `500` e `503`, e limite de segurança por sessão.
- **Pesquisa Web (`search_web_references`):** Usa `ddgs` (DuckDuckGo), 100% gratuito, sem chave de API e sem cartão de crédito, com validação rápida de links.
- **Playwright (`inspect_page_with_playwright`):** Abre URLs reais ou locais (`localhost`), simula `desktop` (1440x900) e `mobile` (390x844), detecta overflow horizontal, captura screenshots em `artifacts/screenshots/` e isola texto externo como dado não confiável.
- **Acesso Seguro a Projetos Frontend (`project_access.py`):** Ferramentas somente leitura (`list_project_structure`, `read_project_file`, `search_project_code`, `inspect_project_stack`) confinadas a `ALPHA_WORKSPACE_ROOT`, com bloqueio de traversal (`..`), symlinks, junctions do Windows, arquivos confidenciais (`.env`, credenciais, `.git`, `node_modules`, ambientes virtuais) e limites de tamanho, resultados e chamadas por sessão.

## Testes

- **Somente testes offline/simulados (sem rede e sem consumo de API):**
  ```powershell
  .\.venv\Scripts\pytest.exe -v -m "not integration"
  ```
- **Todos os testes (incluindo pesquisa real e Playwright):**
  ```powershell
  .\.venv\Scripts\pytest.exe -v
  ```

## Como Iniciar o Agente (Web UI)

```powershell
.\start_web.ps1
```
*(ou `.\.venv\Scripts\adk.exe web .`)*
