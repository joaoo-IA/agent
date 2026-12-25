"""Controle de estado investigativo isolado por tarefa e sessao."""

from __future__ import annotations

from typing import Any, Optional

from google.adk.tools.tool_context import ToolContext

INVESTIGATION_STATE_KEY = "investigation_state"

STATES = {
    "RECEBIDO",
    "CONTEXTUALIZANDO",
    "INVESTIGANDO",
    "APROFUNDANDO",
    "VERIFICANDO",
    "CONCLUIDO",
    "PARCIAL",
    "BLOQUEADO",
}

MAX_RECOVERY_ATTEMPTS = 1


def get_or_init_investigation(
    state: dict[str, Any],
    invocation_id: str,
    objective: str = "",
) -> dict[str, Any]:
    """Obtem ou inicializa o estado investigativo isolado para o invocation_id."""
    current = state.get(INVESTIGATION_STATE_KEY)
    if isinstance(current, dict) and current.get("invocation_id") == invocation_id:
        return current

    inv = {
        "invocation_id": invocation_id,
        "status": "RECEBIDO",
        "objective": objective[:300],
        "hypotheses": [],
        "evidences": [],
        "gaps": [],
        "contradictions": [],
        "operations_count": 0,
        "recovery_attempts": 0,
        "project_inspected": False,
        "sources_investigated": 0,
    }
    state[INVESTIGATION_STATE_KEY] = inv
    return inv


def transition_investigation_state(
    state: dict[str, Any],
    invocation_id: str,
    new_status: str,
    gap: str = "",
    contradiction: str = "",
) -> dict[str, Any]:
    """Executa transicao controlada de estado investigativo."""
    if new_status not in STATES:
        raise ValueError(f"Estado investigativo invalido: {new_status}")

    inv = get_or_init_investigation(state, invocation_id)
    inv["status"] = new_status
    if gap and gap not in inv["gaps"]:
        inv["gaps"].append(gap)
    if contradiction and contradiction not in inv["contradictions"]:
        inv["contradictions"].append(contradiction)
    state[INVESTIGATION_STATE_KEY] = inv
    return inv


def record_investigation_operation(
    tool_context: Optional[ToolContext],
    operation: str,
    evidence_id: str = "",
    project_inspected: bool = False,
) -> None:
    """Registra operacao real no estado investigativo da tarefa."""
    if tool_context is None:
        return
    inv_id = str(getattr(tool_context, "invocation_id", None) or "default")
    inv = get_or_init_investigation(tool_context.state, inv_id)
    inv["operations_count"] += 1
    if inv["status"] in {"RECEBIDO", "CONTEXTUALIZANDO"}:
        inv["status"] = "INVESTIGANDO"
    if evidence_id and evidence_id not in inv["evidences"]:
        inv["evidences"].append(evidence_id)
    if project_inspected:
        inv["project_inspected"] = True
    tool_context.state[INVESTIGATION_STATE_KEY] = inv
