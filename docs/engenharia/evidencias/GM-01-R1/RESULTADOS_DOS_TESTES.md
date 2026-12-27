# Resultados dos Testes — GM-01-R1

Data: 2026-12-27
Ambiente: Windows PowerShell 5.1, Python 3.14.2, pytest 9.2.0

## Execução direcionada
Comando:
```powershell
.\.venv\Scripts\pytest.exe -v tests\test_gm01_r1.py tests\test_etapa01_isolation.py
```
Resultado: **10 passed in 6.81s**

## Suíte offline completa (final)
Comando:
```powershell
.\.venv\Scripts\pytest.exe -v -m "not integration"
```
Resultado: **72 passed, 3 deselected, 20 warnings in 33.86s**

- Testes aprovados: **72**
- Testes reprovados: **0**
- Testes de integração não executados (desselecionados por `-m "not integration"`): **3**
- Warnings: **20** (`DeprecationWarning: GOOGLE_GENAI_USE_VERTEXAI` interno do `google-adk`)
