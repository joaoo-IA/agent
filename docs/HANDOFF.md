# Alpha Design Agent — Technical Handoff (Nicolas)

**Data:** 2026-12-15  
**Workspace:** `c:\Users\Acer\OneDrive\Documentos\designeragente`  
**Objetivo:** Agente autônomo especializado em frontend, UI/UX e direção de design digital, construído sobre **Google ADK (Python)** e **Gemini API (Free Tier)**, com pesquisa web gratuita (`ddgs`), navegação/captura com **Playwright** e análise visual multimodal de screenshots locais.

---

## 1. Arquitetura e Fluxo de Execução

1. **Entrada (`alpha_design_agent/agent.py`):** Define `root_agent` (`google.adk.agents.llm_agent.Agent`) com instruções de planejamento em etapas, diferenciação entre análise visual (imagem) e estrutural (HTML/DOM) e proteção contra *prompt injection* em conteúdos externos.
2. **Camada de Modelo e Resiliência (`alpha_design_agent/config.py`, `alpha_design_agent/resilience.py`):**
   - `resolve_model()` lê variáveis de ambiente (`ALPHA_MODEL_PROVIDER`, `ALPHA_MODEL_ID`, `ALPHA_FALLBACK_MODELS`).
   - Para `gemini`, instancia `ResilientGeminiLlm(BaseLlm)` com **retry exponencial + jitter** (até 3 tentativas por modelo), **timeout de 45s**, tratamento de `429`, `500` e `503`, limite de **60 requisições/sessão** e **fallback automático** (`gemini-3.5-flash-lite` → `gemini-3.1-flash-lite`).
   - Suporta troca futura para `litellm` (`LiteLlm`) via configuração sem alterar o agente.
3. **Fluxo Multimodal de Screenshots (`alpha_design_agent/tools/vision_analysis.py`):**
   - `inspect_page_with_playwright` salva PNGs em `artifacts/screenshots/`.
   - `analyze_screenshot` valida o caminho em `artifacts/screenshots/`, lê os bytes da imagem, salva artefato no ADK (opcional) e registra a fila em `tool_context.state["pending_visual_images"]`.
   - `inject_pending_images_callback` (`before_model_callback`) lê `callback_context.state.get("pending_visual_images")`, limpa com `callback_context.state["pending_visual_images"] = []` e anexa `genai_types.Part.from_bytes(...)` diretamente em `LlmRequest.contents`.

---

## 2. Estrutura de Arquivos

| Arquivo | Responsabilidade |
| :--- | :--- |
| `alpha_design_agent/__init__.py` | Exporta `root_agent` para descoberta pelo Google ADK. |
| `alpha_design_agent/agent.py` | Instancia `root_agent`, `before_model_callback`, prompt e `get_uiux_audit_checklist`. |
| `alpha_design_agent/config.py` | Carrega `.env` e resolve provedor/modelo (`ResilientGeminiLlm` ou `LiteLlm`). |
| `alpha_design_agent/resilience.py` | Retry exponencial + jitter, timeout, fallback de modelos e `AllModelsUnavailableError`. |
| `alpha_design_agent/tools/web_search.py` | `search_web_references` via `ddgs` (DuckDuckGo), cache de consulta, deduplicação por domínio e validação HTTP (`httpx`). |
| `alpha_design_agent/tools/browser_playwright.py` | `inspect_page_with_playwright` (Chromium headless, `desktop` 1440×900 / `mobile` 390×844, métricas DOM e screenshot). |
| `alpha_design_agent/tools/vision_analysis.py` | `analyze_screenshot` e `inject_pending_images_callback` (análise individual/comparação e restrição de diretório). |
| `tests/test_agent.py` | Testes unitários/simulados e de integração (`@pytest.mark.integration`). |
| `pyproject.toml` | Configuração do `pytest` (`pythonpath = ["."]`, marcador `integration`). |
| `start_web.ps1` | Script PowerShell para iniciar `adk web`. |
| `.env.example` / `.gitignore` | Modelo de variáveis de ambiente e proteção contra versionamento de segredos/artefatos. |

---

## 3. Tecnologias, Dependências e Modelos

- **Runtime:** Python `3.14.2` (64-bit).
- **Pacotes instalados na `.venv`:** `google-adk 2.16.1`, `google-genai 3.9.0`, `python-dotenv 1.2.4`, `pytest 9.2.0`, `ddgs 9.16.1`, `playwright 1.66.0` (+ Chromium headless `chromium-1259`).
- **Modelos configurados:**
  - Principal: `gemini-3.5-flash-lite` (multimodal, 1M tokens de contexto).
  - Fallback: `gemini-3.1-flash-lite` (multimodal, 1M tokens de contexto).

---

## 4. Instalação em Outro Computador Windows

```powershell
# 1. Criar e ativar ambiente virtual (Python 3.11+ recomendado; validado em 3.14.2)
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# 2. Instalar dependências e Chromium do Playwright
pip install google-adk python-dotenv pytest ddgs playwright
playwright install chromium

# 3. Configurar variáveis de ambiente (sem versionar .env)
Copy-Item .env.example .env
# Editar .env e preencher GOOGLE_API_KEY (gerada no Google AI Studio)
```

---

## 5. Estado de Validação (Evidências vs. Pendências)

### Efetivamente Validado (com evidência em execução)
- **Suíte anterior completa (`13 passed in 59.27s`):**
  - Resolução de configuração/fallback, erro de provedor inválido, instanciação do `root_agent` e `InMemoryRunner`, ferramenta `get_uiux_audit_checklist`.
  - Recuperação simulada de `503` com fallback para `gemini-3.1-flash-lite` e erro `AllModelsUnavailableError` quando ambos falham.
  - Pesquisa real via `ddgs` (`test_real_web_search_ddgs`), deduplicação de domínios e cache.
  - Navegação real e captura de screenshot mobile/desktop em `https://example.com` via Playwright.
  - Bloqueio de *path traversal* (`../.env`), limite de chamadas em código e encaminhamento binário de PNGs reais em `LlmRequest.contents` (com `FakeCtx` em `dict`).

### Implementado, mas Ainda Não Validado / Inconclusivo
- **Correção do `State` real do ADK (`inject_pending_images_callback`):**
  - No `adk web`, ocorreu `AttributeError: 'State' object has no attribute 'pop'`.
  - **Correção aplicada em `vision_analysis.py`:** substituição de `.pop()` por `callback_context.state.get(PENDING_IMAGES_STATE_KEY)` seguido de `callback_context.state[PENDING_IMAGES_STATE_KEY] = []`.
  - **Estado dos testes após essa alteração:** a execução de regressão usando `google.adk.sessions.state.State(value={}, delta={})` (`test_analyze_screenshot_multimodal_binary_injection`) encerrou com `exit code 1` sem imprimir `PASSED`/`FAILED`; a suíte `not integration` anterior havia travado em `test_simulated_503_recovery_and_fallback`. **Portanto, a correção com `State` real do ADK ainda precisa ser revalidada em execução limpa.**
- **Fluxo completo no `adk web` com API real:** interpretação visual real pelo Gemini após `analyze_screenshot` (como no teste de `https://booksy.com/en-us/`) ainda não foi revalidada após a correção do `State`.

---

## 6. Problemas Conhecidos e Dívidas Técnicas

- **Contadores globais em memória:** `_analyze_call_count`, `_search_call_count`, `_browser_call_count` e `_request_count` são globais por processo/instância (não isolados por `session_id` em uso concorrente).
- **Dependência de rede/cota:** `ddgs` e `ResilientGeminiLlm` dependem de disponibilidade externa e cotas gratuitas do projeto no Google AI Studio (RPM/TPM/RPD).
- **Normalização de URLs do `ddgs`:** `ddgs` pode retornar caminhos relativos (`/go/v1/...`), já tratados em `_normalize_url`.

---

## 7. Como Iniciar e Testar Manualmente

```powershell
# Iniciar interface web do ADK
.\start_web.ps1
# ou: .\.venv\Scripts\adk.exe web .
```

**Testes manuais sugeridos no `adk web`:**
1. **Pesquisa + Playwright + Visão:** *"Acesse https://example.com em modo mobile com Playwright, capture a screenshot e use analyze_screenshot para analisar cores, tipografia, espaçamentos e hierarquia."*
2. **Comparação:** *"Abra https://example.com em desktop e mobile, capture ambas e compare com analyze_screenshot."*

---

## 8. Segurança e Confidencialidade

- **Nunca** versionar `.env`, chaves `GOOGLE_API_KEY` ou screenshots em `artifacts/` (já listados no `.gitignore`).
- No **Free Tier** do Google AI Studio, entradas e saídas podem ser usadas pelo Google para melhoria de modelos: **não enviar código proprietário, credenciais ou dados sensíveis**.
