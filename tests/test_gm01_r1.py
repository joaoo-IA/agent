"""Testes comportamentais offline para a missao corretiva GM-01-R1."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest
from google.genai import types as genai_types

from alpha_design_agent.tools import (
    ContextContract,
    compute_project_id,
    compute_snapshot_hash,
    get_or_init_project_context,
    reset_write_state,
    rollback_frontend_changes,
    start_local_preview,
    stop_local_preview,
    validate_context_contract,
    verify_delivery_claims_callback,
    write_frontend_file,
)
from alpha_design_agent.tools.runtime_guardrails import (
    ACTIVE_PROJECT_KEY,
    record_playwright_validation,
)


def _fake_ctx(state: dict, session_id: str, invocation_id: str):
    return SimpleNamespace(
        state=state,
        session=SimpleNamespace(id=session_id),
        invocation_id=invocation_id,
    )


def _fake_response(text: str):
    return SimpleNamespace(
        content=genai_types.Content(role="model", parts=[genai_types.Part(text=text)])
    )


def test_context_contract_fields_and_validation(tmp_path: Path):
    proj = tmp_path / "proj_alpha"
    proj.mkdir()
    (proj / "index.html").write_text("<h1>Alpha</h1>", encoding="utf-8")

    state: dict = {}
    ctx = get_or_init_project_context(
        state,
        str(proj),
        session_id="sess-1",
        execution_id="exec-1",
        objective="Refinar hero",
        acceptance_criteria=["render saudavel"],
    )
    ok, errors = validate_context_contract(ctx)
    assert ok, errors
    assert ctx["project_id"] == compute_project_id(proj)
    assert ctx["project_root"] == str(proj.resolve())
    assert ctx["write_root"] == str(proj.resolve())
    assert ctx["snapshot_hash"] == compute_snapshot_hash(proj)
    assert ctx["permissions"]["write"] is True
    assert ctx["concurrency_key"] == f"sess-1:{ctx['project_id']}"
    assert isinstance(ContextContract(**ctx).to_dict(), dict)

    # Divergencia de write_root vs project_root deve falhar
    bad = dict(ctx, write_root=str((tmp_path / "other").resolve()))
    ok_bad, errs_bad = validate_context_contract(bad)
    assert not ok_bad
    assert any("Divergencia" in e for e in errs_bad)


def test_write_initializes_contract_and_uses_session_scoped_counters(tmp_path: Path, monkeypatch):
    reset_write_state()
    proj = tmp_path / "proj_write"
    proj.mkdir()
    (proj / "index.html").write_text("<h1>Init</h1>", encoding="utf-8")
    monkeypatch.setenv("ALPHA_WRITE_ROOT", str(proj))

    state_a: dict = {}
    ctx_a = _fake_ctx(state_a, "sess-A", "inv-A")
    res = write_frontend_file("index.html", "<h1>Edited</h1>", tool_context=ctx_a)
    assert res["status"] == "success"
    assert ACTIVE_PROJECT_KEY in state_a
    assert state_a[ACTIVE_PROJECT_KEY]["project_id"] == compute_project_id(proj)
    assert state_a[ACTIVE_PROJECT_KEY]["task_state"] == "WRITTEN"

    # Sessao B tem contador independente
    state_b: dict = {}
    ctx_b = _fake_ctx(state_b, "sess-B", "inv-B")
    res_b = write_frontend_file("style.css", "body { color: red; }", tool_context=ctx_b)
    assert res_b["status"] == "success"
    assert state_b[ACTIVE_PROJECT_KEY]["files_written"] == ["style.css"]


def test_rollback_detects_external_drift_and_wrong_root(tmp_path: Path, monkeypatch):
    reset_write_state()
    proj_a = tmp_path / "proj_a"
    proj_b = tmp_path / "proj_b"
    proj_a.mkdir()
    proj_b.mkdir()
    (proj_a / "index.html").write_text("<h1>Original A</h1>", encoding="utf-8")
    (proj_b / "index.html").write_text("<h1>Original B</h1>", encoding="utf-8")

    monkeypatch.setenv("ALPHA_WRITE_ROOT", str(proj_a))
    state_a: dict = {}
    ctx_a = _fake_ctx(state_a, "sess-rb", "inv-rb")
    assert write_frontend_file("index.html", "<h1>Agente A</h1>", tool_context=ctx_a)["status"] == "success"

    # Tentar rollback com outro projeto (proj_b) nao deve reverter proj_a
    state_b = {ACTIVE_PROJECT_KEY: {"write_root": str(proj_b.resolve()), "permissions": {"write": True}}}
    ctx_b = _fake_ctx(state_b, "sess-rb", "inv-rb")
    res_wrong = rollback_frontend_changes("index.html", tool_context=ctx_b)
    assert res_wrong["status"] == "error"

    # Drift externo apos escrita do agente deve bloquear rollback
    (proj_a / "index.html").write_text("<h1>Usuario alterou</h1>", encoding="utf-8")
    res_drift = rollback_frontend_changes("index.html", tool_context=ctx_a)
    assert res_drift["status"] == "error"
    assert res_drift.get("error_code") == "rollback_external_drift"
    assert (proj_a / "index.html").read_text(encoding="utf-8") == "<h1>Usuario alterou</h1>"


def test_preview_owner_isolation_blocks_other_project_and_session(tmp_path: Path, monkeypatch):
    stop_local_preview()
    proj_1 = tmp_path / "p1"
    proj_2 = tmp_path / "p2"
    proj_1.mkdir()
    proj_2.mkdir()
    (proj_1 / "index.html").write_text("<h1>P1</h1>", encoding="utf-8")
    (proj_2 / "index.html").write_text("<h1>P2</h1>", encoding="utf-8")

    state_1: dict = {}
    get_or_init_project_context(state_1, str(proj_1), session_id="s1")
    ctx_1 = _fake_ctx(state_1, "s1", "i1")

    state_2: dict = {}
    get_or_init_project_context(state_2, str(proj_2), session_id="s2")
    ctx_2 = _fake_ctx(state_2, "s2", "i2")

    try:
        started = start_local_preview(port=8131, tool_context=ctx_1)
        assert started["status"] == "success"
        assert started["owner"]["project_id"] == compute_project_id(proj_1)

        # Outro projeto/sessao nao pode reusar nem encerrar o preview de s1
        conflict_start = start_local_preview(port=8131, tool_context=ctx_2)
        assert conflict_start["status"] == "error"
        assert conflict_start["error_code"] == "preview_owner_conflict"

        conflict_stop = stop_local_preview(tool_context=ctx_2)
        assert conflict_stop["status"] == "error"
        assert conflict_stop["error_code"] == "preview_owner_conflict"

        # Dono pode encerrar normalmente
        stopped = stop_local_preview(tool_context=ctx_1)
        assert stopped["status"] == "success"
    finally:
        stop_local_preview()


def test_verify_delivery_detects_project_mismatch_and_external_drift(tmp_path: Path, monkeypatch):
    reset_write_state()
    proj = tmp_path / "proj_unseen"
    proj.mkdir()
    (proj / "index.html").write_text("<h1>Unseen</h1>", encoding="utf-8")
    monkeypatch.setenv("ALPHA_WRITE_ROOT", str(proj))

    state: dict = {}
    ctx = _fake_ctx(state, "sess-v", "inv-v")
    assert write_frontend_file("index.html", "<h1>V2</h1>", tool_context=ctx)["status"] == "success"
    record_playwright_validation(ctx, render_healthy=True, render_issues=[])
    assert state[ACTIVE_PROJECT_KEY]["task_state"] == "VALIDATED"
    assert len(state[ACTIVE_PROJECT_KEY]["valid_evidence_ids"]) == 1

    # Sem drift, verificador aprova (retorna None)
    assert verify_delivery_claims_callback(ctx, _fake_response("Concluido.")) is None

    # Simula evidencia de outro projeto -> deve bloquear/continuar
    state[ACTIVE_PROJECT_KEY]["last_validated_project_id"] = "proj-outro"
    res_mismatch = verify_delivery_claims_callback(ctx, _fake_response("Concluido."))
    assert res_mismatch is not None
    assert "outro projeto" in res_mismatch.content.parts[0].text.lower()

    # Restaura project_id, mas altera arquivo no disco (drift externo) -> deve detectar
    state[ACTIVE_PROJECT_KEY]["last_validated_project_id"] = state[ACTIVE_PROJECT_KEY]["project_id"]
    (proj / "index.html").write_text("<h1>Drift</h1>", encoding="utf-8")
    res_drift = verify_delivery_claims_callback(ctx, _fake_response("Concluido."))
    assert res_drift is not None
    assert "drift" in res_drift.content.parts[0].text.lower()
