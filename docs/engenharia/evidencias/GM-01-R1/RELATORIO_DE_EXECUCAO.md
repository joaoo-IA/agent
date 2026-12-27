# Relatório de Execução — GM-01-R1

Data: 2026-12-27
Branch: `feat/research-intelligence` (HEAD `bd03eb3`, sem commit/push/merge)

## Alterações implementadas no código

1. **`alpha_design_agent/tools/runtime_guardrails.py`**
   - Adicionado `ContextContract` (dataclass tipada) com: `project_id`, `project_root`, `read_roots`, `write_root`, `task_id`, `execution_id`, `session_id`, `parent_task_id`, `snapshot_hash`, `objective`, `acceptance_criteria`, `task_state`, `permissions`, `valid_evidence_ids`, `active_decisions`, `superseded_decisions`, `concurrency_key`, além de `last_validated_project_id`, `last_validated_snapshot_hash` e contadores de escrita/validação.
   - Adicionadas `compute_project_id`, `compute_snapshot_hash` e `validate_context_contract`.
   - `record_write_operation` invalida evidências anteriores, limpa `valid_evidence_ids`, atualiza `snapshot_hash` e muda `task_state` para `WRITTEN`.
   - `record_playwright_validation` vincula o resultado ao `project_id` e `snapshot_hash` atuais, emitindo `ev_id` rastreável.
   - `verify_delivery_claims_callback` detecta divergência de `project_id` (`last_validated_project_id != project_id`) e drift externo no disco (`compute_snapshot_hash(root) != last_validated_snapshot_hash`).

2. **`alpha_design_agent/tools/project_write.py`**
   - `_get_write_root(tool_context)` exige `ALPHA_WRITE_ROOT` configurado no ambiente e respeita `permissions["write"]` e `write_root` do `ContextContract` quando ativo.
   - Contador de escritas migrado de global (`_write_call_count`) para por sessão (`_write_call_counts: dict[str, int]`).
   - `get_or_init_project_context` é chamado **antes** da gravação no disco (corrige F03).
   - Backups indexados por `(project_id, inv_id)` com `pre_hash`, `post_hash` e `root`.
   - `rollback_frontend_changes` bloqueia rollback com `rollback_root_mismatch` (raiz errada) e `rollback_external_drift` (arquivo modificado externamente após escrita do agente).

3. **`alpha_design_agent/tools/preview_server.py`**
   - Adicionado ownership `_server_owner` (`project_id`, `session_id`, `task_id`, `root`).
   - `start_local_preview` e `stop_local_preview` aceitam `tool_context` e retornam `error_code: "preview_owner_conflict"` se outro projeto/sessão tentar reusar ou encerrar o preview ativo.

4. **`alpha_design_agent/tools/__init__.py`**
   - Exportados `ContextContract`, `compute_project_id`, `compute_snapshot_hash` e `validate_context_contract`.

5. **`tests/test_gm01_r1.py`**
   - 5 novos testes comportamentais offline cobrindo validação do contrato, inicialização pré-escrita e contadores por sessão, rollback contra raiz incorreta e drift externo, conflito de ownership no preview, e detecção de `project_mismatch` / `drift` no verificador de entrega.

## Resultados dos testes

- Direcionados (`tests/test_gm01_r1.py` + `tests/test_etapa01_isolation.py`): **10 passed in 6.81s**
- Suíte offline completa (`pytest -v -m "not integration"`): **72 passed, 3 deselected, 20 warnings in 33.03s**

## Restrições respeitadas

- Nenhum commit, push ou merge realizado.
- Nenhuma chamada real à API Gemini.
- Nenhuma dependência instalada.
- `demo_frontend/`, `Reserva` e `docs/engenharia/ALPHA_GUIA_MESTRE.md` preservados sem modificação.
