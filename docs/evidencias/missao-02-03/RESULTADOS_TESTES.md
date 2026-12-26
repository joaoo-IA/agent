# Resultados dos Testes — Missão Consolidada 02 + 03

- **Testes direcionados (`.\.venv\Scripts\pytest.exe -v tests\test_mission03_consolidated.py`):**
  - `test_1_ddg_uddg_redirect_unwrapped_prevents_410`: PASSED
  - `test_2_adaptive_recovery_falls_back_to_second_candidate_on_403`: PASSED
  - Total: **2 passed in 16.60s**

- **Suíte offline completa (`.\.venv\Scripts\pytest.exe -v -m "not integration"`):**
  - Total: **57 passed, 3 deselected in 58.25s**
  - Testes `@pytest.mark.integration` (3) não executados por restrição de não chamar API externa nesta etapa.
