# Comandos Executados — GM-01-R1

1. `.\.venv\Scripts\pytest.exe -v tests\test_gm01_r1.py tests\test_etapa01_isolation.py`
   - 1ª execução: `1 failed, 9 passed in 10.02s` (capturou regressão de segurança em `test_t08_t09_security_and_ambiguity_block`).
   - 2ª execução (após correção em `project_write.py`): `10 passed in 6.81s`.
2. `.\.venv\Scripts\pytest.exe -v -m "not integration"`
   - 1ª execução: `72 passed, 3 deselected, 20 warnings in 33.03s`.
   - 2ª execução (após integração no `AlphaOrchestratorAgent` e `record_rollback_operation`): `72 passed, 3 deselected, 20 warnings in 33.86s`.
3. `git diff -- alpha_design_agent/ tests/ > docs/engenharia/evidencias/GM-01-R1/ALTERACOES_REALIZADAS.patch`
4. `git status --short`
