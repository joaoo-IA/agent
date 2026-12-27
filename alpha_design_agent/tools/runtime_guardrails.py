"""Guardrails deterministicos baseados em Context Contract, operacoes reais e verificacao."""

from __future__ import annotations

import hashlib
import re
import uuid
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Optional

from google.adk.agents.callback_context import CallbackContext
from google.adk.models.llm_response import LlmResponse
from google.adk.tools.tool_context import ToolContext
from google.genai import types as genai_types

ACTIVE_PROJECT_KEY = "active_project_context"
MAX_DEV_RECOVERY_ATTEMPTS = 2

_SNAPSHOT_IGNORED = {".git", "node_modules", ".venv", "venv", "__pycache__"}
_SNAPSHOT_EXTENSIONS = {".html", ".css", ".js", ".jsx", ".ts", ".tsx", ".json", ".md"}


def compute_project_id(root: Path | str) -> str:
    """Computa identificador deterministico e verificavel a partir do caminho canonico."""
    if not root:
        return ""
    try:
        canonical = str(Path(root).resolve()).lower()
    except Exception:
        canonical = str(root).strip().lower()
    return "proj-" + hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:16]


def compute_snapshot_hash(root: Path | str) -> str:
    """Computa hash deterministico dos arquivos frontend do projeto para detectar drift."""
    if not root:
        return ""
    p = Path(root)
    if not p.is_dir():
        return ""
    hasher = hashlib.sha256()
    try:
        resolved = p.resolve()
        for item in sorted(resolved.rglob("*")):
            if not item.is_file():
                continue
            rel = item.relative_to(resolved)
            if any(part.lower() in _SNAPSHOT_IGNORED for part in rel.parts):
                continue
            if item.suffix.lower() not in _SNAPSHOT_EXTENSIONS:
                continue
            hasher.update(str(rel).replace("\\", "/").encode("utf-8"))
            hasher.update(b"\0")
            try:
                hasher.update(item.read_bytes())
            except OSError:
                hasher.update(b"<unreadable>")
            hasher.update(b"\0")
    except OSError:
        return ""
    return hasher.hexdigest()[:16]


@dataclass
class ContextContract:
    """Contrato tipado e centralizado de identidade, permissoes e evidencias do projeto ativo."""

    project_id: str = ""
    project_root: str = ""
    read_roots: list[str] = field(default_factory=list)
    write_root: str = ""
    task_id: str = ""
    execution_id: str = ""
    session_id: str = ""
    parent_task_id: str = ""
    snapshot_hash: str = ""
    objective: str = ""
    acceptance_criteria: list[str] = field(default_factory=list)
    task_state: str = "INIT"
    permissions: dict[str, bool] = field(
        default_factory=lambda: {"read": True, "write": False, "preview": False, "rollback": False}
    )
    valid_evidence_ids: list[str] = field(default_factory=list)
    active_decisions: list[str] = field(default_factory=list)
    superseded_decisions: list[str] = field(default_factory=list)
    concurrency_key: str = ""
    files_written: list[str] = field(default_factory=list)
    last_write_seq: int = 0
    last_validated_seq: int = 0
    last_validated_project_id: str = ""
    last_validated_snapshot_hash: str = ""
    last_render_healthy: Optional[bool] = None
    last_render_issues: list[str] = field(default_factory=list)
    dev_recovery_attempts: int = 0

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def validate_context_contract(ctx: Any) -> tuple[bool, list[str]]:
    """Valida deterministicamente um ContextContract serializado."""
    errors: list[str] = []
    if not isinstance(ctx, dict):
        return False, ["ContextContract deve ser um dict."]
    for required in ("project_id", "project_root", "task_id", "permissions"):
        if required not in ctx:
            errors.append(f"Campo obrigatorio ausente: '{required}'.")
    perms = ctx.get("permissions")
    if perms is not None and not isinstance(perms, dict):
        errors.append("Campo 'permissions' deve ser um dict.")
    if ctx.get("write_root") and ctx.get("project_root"):
        try:
            w = Path(ctx["write_root"]).resolve()
            p = Path(ctx["project_root"]).resolve()
            if w != p:
                errors.append(
                    f"Divergencia entre project_root ('{p}') e write_root ('{w}')."
                )
        except Exception:
            errors.append("Falha ao normalizar project_root/write_root.")
    return len(errors) == 0, errors


def _extract_ids(tool_or_cb_context: Any) -> tuple[str, str]:
    if tool_or_cb_context is None:
        return "default", "default"
    inv_id = str(getattr(tool_or_cb_context, "invocation_id", None) or "default")
    session = getattr(tool_or_cb_context, "session", None)
    sess_id = str(getattr(session, "id", None) or inv_id)
    return inv_id, sess_id


def get_or_init_project_context(
    state: dict[str, Any],
    write_root: str = "",
    *,
    read_root: str = "",
    task_id: str = "",
    execution_id: str = "",
    session_id: str = "",
    parent_task_id: str = "",
    objective: str = "",
    acceptance_criteria: Optional[list[str]] = None,
) -> dict[str, Any]:
    """Mantem identidade unica do projeto ativo; invalida evidencias se o projeto mudar."""
    resolved_write = str(Path(write_root).resolve()) if write_root else ""
    resolved_read = str(Path(read_root).resolve()) if read_root else ""
    target_root = resolved_write or resolved_read

    ctx = state.get(ACTIVE_PROJECT_KEY)
    if isinstance(ctx, dict) and (
        not target_root
        or ctx.get("write_root") == resolved_write
        and (not resolved_read or ctx.get("project_root") == resolved_read)
    ):
        # Garante campos obrigatorios mesmo em estados legados minimos
        if "project_id" not in ctx and (ctx.get("write_root") or ctx.get("project_root")):
            root_val = ctx.get("write_root") or ctx.get("project_root") or ""
            ctx["project_id"] = compute_project_id(root_val)
            ctx["project_root"] = root_val
        ctx.setdefault("read_roots", [ctx.get("project_root")] if ctx.get("project_root") else [])
        ctx.setdefault("task_id", task_id or f"task-{uuid.uuid4().hex[:8]}")
        ctx.setdefault("execution_id", execution_id or "default")
        ctx.setdefault("session_id", session_id or "default")
        ctx.setdefault("parent_task_id", parent_task_id)
        ctx.setdefault("snapshot_hash", compute_snapshot_hash(ctx.get("project_root", "")))
        ctx.setdefault("objective", objective)
        ctx.setdefault("acceptance_criteria", list(acceptance_criteria or []))
        ctx.setdefault("task_state", "ACTIVE")
        has_write = bool(ctx.get("write_root"))
        ctx.setdefault(
            "permissions",
            {"read": True, "write": has_write, "preview": has_write, "rollback": has_write},
        )
        ctx.setdefault("valid_evidence_ids", [])
        ctx.setdefault("active_decisions", [])
        ctx.setdefault("superseded_decisions", [])
        ctx.setdefault(
            "concurrency_key", f"{ctx.get('session_id', 'default')}:{ctx.get('project_id', '')}"
        )
        ctx.setdefault("last_validated_project_id", "")
        ctx.setdefault("last_validated_snapshot_hash", "")
        state[ACTIVE_PROJECT_KEY] = ctx
        return ctx

    project_id = compute_project_id(target_root)
    read_roots = [target_root] if target_root else []
    has_write = bool(resolved_write)
    eff_session = session_id or "default"
    eff_task = task_id or f"task-{uuid.uuid4().hex[:8]}"

    contract = ContextContract(
        project_id=project_id,
        project_root=target_root,
        read_roots=read_roots,
        write_root=resolved_write,
        task_id=eff_task,
        execution_id=execution_id or "default",
        session_id=eff_session,
        parent_task_id=parent_task_id,
        snapshot_hash=compute_snapshot_hash(target_root),
        objective=objective,
        acceptance_criteria=list(acceptance_criteria or []),
        task_state="ACTIVE" if target_root else "INIT",
        permissions={
            "read": True,
            "write": has_write,
            "preview": has_write,
            "rollback": has_write,
        },
        concurrency_key=f"{eff_session}:{project_id}",
    )
    fresh = contract.to_dict()
    state[ACTIVE_PROJECT_KEY] = fresh
    return fresh


def record_write_operation(
    tool_context: Optional[ToolContext],
    write_root: str,
    rel_path: str,
) -> None:
    """Registra escrita real, atualiza snapshot_hash e invalida validacoes visuais anteriores."""
    if tool_context is None or not hasattr(tool_context, "state"):
        return
    inv_id, sess_id = _extract_ids(tool_context)
    ctx = get_or_init_project_context(
        tool_context.state,
        write_root,
        execution_id=inv_id,
        session_id=sess_id,
    )
    if rel_path not in ctx["files_written"]:
        ctx["files_written"].append(rel_path)
    ctx["last_write_seq"] += 1
    ctx["last_render_healthy"] = None
    ctx["last_render_issues"] = []
    ctx["valid_evidence_ids"] = []
    ctx["last_validated_project_id"] = ""
    ctx["last_validated_snapshot_hash"] = ""
    ctx["snapshot_hash"] = compute_snapshot_hash(write_root)
    ctx["task_state"] = "WRITTEN"
    tool_context.state[ACTIVE_PROJECT_KEY] = ctx


def record_rollback_operation(
    tool_context: Optional[ToolContext],
    write_root: str,
    reverted_files: list[str],
) -> None:
    """Invalida evidencias e atualiza snapshot_hash apos rollback (H07, H08)."""
    if tool_context is None or not hasattr(tool_context, "state"):
        return
    inv_id, sess_id = _extract_ids(tool_context)
    ctx = get_or_init_project_context(
        tool_context.state,
        write_root,
        execution_id=inv_id,
        session_id=sess_id,
    )
    ctx["valid_evidence_ids"] = []
    ctx["last_validated_project_id"] = ""
    ctx["last_validated_snapshot_hash"] = ""
    ctx["last_render_healthy"] = None
    ctx["last_render_issues"] = []
    ctx["snapshot_hash"] = compute_snapshot_hash(write_root)
    ctx["task_state"] = "ACTIVE"
    if reverted_files:
        ctx["active_decisions"].append(f"rollback:{','.join(reverted_files)}")
    tool_context.state[ACTIVE_PROJECT_KEY] = ctx


def record_playwright_validation(
    tool_context: Optional[ToolContext],
    render_healthy: bool,
    render_issues: list[str],
    *,
    url: str = "",
    viewport: str = "",
) -> None:
    """Vincula resultado real do Playwright ao project_id, snapshot_hash, url e viewport."""
    if tool_context is None or not hasattr(tool_context, "state"):
        return
    # Impede que screenshots de paginas externas validem alteracoes locais (F09)
    if url and not (
        url.startswith("http://127.0.0.1")
        or url.startswith("http://localhost")
        or url == "preview_local"
    ):
        return
    ctx = get_or_init_project_context(tool_context.state)
    current_root = ctx.get("write_root") or ctx.get("project_root") or ""
    snap = compute_snapshot_hash(current_root)
    ctx["snapshot_hash"] = snap
    ctx["last_validated_seq"] = ctx["last_write_seq"]
    ctx["last_validated_project_id"] = ctx.get("project_id", "")
    ctx["last_validated_snapshot_hash"] = snap
    ctx["last_validated_url"] = url
    ctx["last_validated_viewport"] = viewport
    ctx["last_render_healthy"] = render_healthy
    ctx["last_render_issues"] = list(render_issues)
    if render_healthy:
        ev_id = f"pw-{ctx.get('project_id', 'unknown')[:10]}-seq{ctx['last_write_seq']}-{snap[:8]}"
        if ev_id not in ctx["valid_evidence_ids"]:
            ctx["valid_evidence_ids"].append(ev_id)
        ctx["task_state"] = "VALIDATED"
    else:
        ctx["task_state"] = "BLOCKED"
    tool_context.state[ACTIVE_PROJECT_KEY] = ctx


def check_static_frontend_compatibility(root: Path) -> dict[str, Any]:
    """Verifica compatibilidade de projeto estatico antes do preview."""
    issues: list[str] = []
    html_files = list(root.glob("*.html"))
    css_files = list(root.glob("*.css"))

    html_combined = "\n".join(p.read_text(encoding="utf-8", errors="ignore") for p in html_files)
    css_combined = "\n".join(p.read_text(encoding="utf-8", errors="ignore") for p in css_files)

    has_tailwind_directive = "@tailwind" in css_combined
    has_tailwind_cdn = "cdn.tailwindcss.com" in html_combined
    if has_tailwind_directive and not has_tailwind_cdn:
        issues.append("Diretivas @tailwind encontradas no CSS sem compilacao ou CDN no HTML.")

    if re.search(r'<script[^>]+src=["\']/src/main\.(jsx|tsx|ts|js)["\']', html_combined):
        issues.append("Shell React/Vite (/src/main.*) detectado em servidor estatico sem build.")

    for ref in re.findall(r'(?:href|src)=["\']([^"\':#?]+)["\']', html_combined):
        if ref.startswith("//"):
            continue
        target = (root / ref.lstrip("/")).resolve()
        if target.is_relative_to(root.resolve()) and not target.exists():
            issues.append(f"Asset ou arquivo local referenciado nao encontrado: '{ref}'.")

    return {"compatible": len(issues) == 0, "issues": issues}


def verify_delivery_claims_callback(
    callback_context: CallbackContext, llm_response: LlmResponse
) -> Optional[LlmResponse]:
    """Verificador deterministico baseado em ContextContract, operacoes reais e snapshot."""
    if not llm_response.content or not llm_response.content.parts:
        return None
    if any(getattr(p, "function_call", None) is not None for p in llm_response.content.parts):
        return None

    ctx = callback_context.state.get(ACTIVE_PROJECT_KEY)
    if not isinstance(ctx, dict) or ctx.get("last_write_seq", 0) == 0:
        return None

    current_project_id = ctx.get("project_id", "")
    validated_project_id = ctx.get("last_validated_project_id", "")
    project_mismatch = bool(
        validated_project_id and current_project_id and validated_project_id != current_project_id
    )

    current_root = ctx.get("write_root") or ctx.get("project_root") or ""
    drift_detected = False
    if current_root and ctx.get("last_validated_snapshot_hash"):
        current_snap = compute_snapshot_hash(current_root)
        if current_snap and current_snap != ctx["last_validated_snapshot_hash"]:
            drift_detected = True

    needs_validation = (
        ctx.get("last_validated_seq", 0) < ctx["last_write_seq"]
        or project_mismatch
        or drift_detected
    )
    render_failed = ctx.get("last_render_healthy") is False

    if needs_validation or render_failed:
        attempts = int(ctx.get("dev_recovery_attempts", 0))
        if project_mismatch:
            reason = "Evidencia de validacao pertence a outro projeto."
        elif drift_detected:
            reason = "Arquivos do projeto foram modificados apos a ultima validacao (drift)."
        elif needs_validation:
            reason = "Alteracoes ainda nao validadas no Playwright apos a ultima edicao."
        else:
            reason = (
                f"Falhas de renderizacao detectadas: "
                f"{', '.join(ctx.get('last_render_issues') or ['erro'])}."
            )

        if attempts < MAX_DEV_RECOVERY_ATTEMPTS:
            ctx["dev_recovery_attempts"] = attempts + 1
            callback_context.state[ACTIVE_PROJECT_KEY] = ctx
            inv_id = str(getattr(callback_context, "invocation_id", None) or "default")
            callback_context.state["pending_recovered_evidence"] = {
                "invocation_id": inv_id,
                "url": "preview_local",
                "title": "Verificacao Frontend Obrigatoria",
                "content_hash": f"seq-{ctx['last_write_seq']}",
                "excerpt": (
                    f"{reason} Execute start_local_preview + inspect_page_with_playwright "
                    "e corrija antes de concluir."
                ),
            }
            return LlmResponse(
                content=genai_types.Content(
                    role="model",
                    parts=[
                        genai_types.Part(
                            text=f"[CONTINUACAO DE VERIFICACAO FRONTEND] {reason}"
                        )
                    ],
                )
            )

        return LlmResponse(
            content=genai_types.Content(
                role="model",
                parts=[
                    genai_types.Part(
                        text=(
                            f"[BLOQUEIO DE VERIFICAÇÃO FRONTEND] Limite de {MAX_DEV_RECOVERY_ATTEMPTS} "
                            f"tentativas de autocorrecao atingido. Pendencia: {reason}"
                        )
                    )
                ],
            )
        )

    return None
