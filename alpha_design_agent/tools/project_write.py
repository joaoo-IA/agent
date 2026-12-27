"""Ferramentas de edicao controlada de frontend, diff e rollback seguro."""

from __future__ import annotations

import difflib
import hashlib
import os
from pathlib import Path
from typing import Any, Optional

from google.adk.tools.tool_context import ToolContext

from .runtime_guardrails import (
    ACTIVE_PROJECT_KEY,
    compute_project_id,
    get_or_init_project_context,
    record_rollback_operation,
    record_write_operation,
)

ALLOWED_WRITE_EXTENSIONS = {".html", ".css", ".js", ".jsx", ".ts", ".tsx", ".json", ".md"}
BLOCKED_SEGMENTS = {".git", "node_modules", ".venv", "venv", "__pycache__"}
BLOCKED_FILENAMES = {".env", ".env.local", "credentials.json", "package-lock.json"}
MAX_WRITE_BYTES = 100_000
MAX_WRITE_CALLS_PER_SESSION = 12
MAX_SELF_CORRECTION_ATTEMPTS = 2

_write_call_counts: dict[str, int] = {}
_backups: dict[tuple[str, str], dict[str, dict[str, Any]]] = {}
_correction_counts: dict[str, int] = {}


def _hash_text(text: str | None) -> str:
    if text is None:
        return "<missing>"
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def reset_write_state() -> None:
    """Reseta contadores e backups em memoria (util em testes)."""
    _write_call_counts.clear()
    _backups.clear()
    _correction_counts.clear()


def _extract_session_and_inv(tool_context: Optional[ToolContext]) -> tuple[str, str]:
    if tool_context is None:
        return "default", "default"
    inv_id = str(getattr(tool_context, "invocation_id", None) or "default")
    session = getattr(tool_context, "session", None)
    sess_id = str(getattr(session, "id", None) or inv_id)
    return sess_id, inv_id


def _get_write_root(tool_context: Optional[ToolContext] = None) -> Path:
    """Resolve a raiz de escrita usando o ContextContract quando ativo; exige ALPHA_WRITE_ROOT."""
    raw = os.getenv("ALPHA_WRITE_ROOT", "").strip()
    if not raw:
        raise PermissionError(
            "ALPHA_WRITE_ROOT nao configurado. Edicao bloqueada por seguranca."
        )

    if tool_context is not None and hasattr(tool_context, "state"):
        ctx = tool_context.state.get(ACTIVE_PROJECT_KEY)
        if isinstance(ctx, dict) and ctx.get("write_root"):
            perms = ctx.get("permissions") or {}
            if isinstance(perms, dict) and perms.get("write") is False:
                raise PermissionError(
                    "Permissao de escrita negada pelo ContextContract do projeto ativo."
                )
            root = Path(ctx["write_root"]).resolve()
            if not root.is_dir():
                raise FileNotFoundError(f"write_root do contrato invalido: '{root}'.")
            return root

    root = Path(raw).resolve()
    if not root.is_dir():
        raise FileNotFoundError(f"ALPHA_WRITE_ROOT invalido: '{root}'.")
    return root


def _validate_write_target(
    rel_path: str, tool_context: Optional[ToolContext] = None
) -> tuple[Path, Path]:
    root = _get_write_root(tool_context)
    if not rel_path or Path(rel_path).is_absolute() or ".." in Path(rel_path).parts:
        raise PermissionError(f"Caminho nao permitido para escrita: '{rel_path}'.")

    for part in Path(rel_path).parts:
        low = part.lower()
        if low in BLOCKED_SEGMENTS or low in BLOCKED_FILENAMES or low.startswith(".env"):
            raise PermissionError(f"Segmento bloqueado para escrita: '{part}'.")

    candidate = (root / rel_path).resolve()
    if not candidate.is_relative_to(root):
        raise PermissionError(f"Escape da raiz de escrita bloqueado: '{rel_path}'.")

    if candidate.suffix.lower() not in ALLOWED_WRITE_EXTENSIONS:
        raise PermissionError(
            f"Extensao '{candidate.suffix}' nao permitida para escrita frontend."
        )
    return root, candidate


def write_frontend_file(
    relative_path: str,
    content: str,
    is_self_correction: bool = False,
    tool_context: Optional[ToolContext] = None,
) -> dict[str, Any]:
    """Cria ou atualiza um arquivo frontend autorizado no projeto ativo com backup e diff.

    Args:
        relative_path: Caminho relativo dentro da raiz de escrita autorizada.
        content: Conteudo completo a gravar.
        is_self_correction: True se for tentativa de autocorrecao (limite de 2 por tarefa).
        tool_context: Contexto opcional do ADK.
    """
    sess_id, inv_id = _extract_session_and_inv(tool_context)
    used_writes = _write_call_counts.get(sess_id, 0) + 1
    if used_writes > MAX_WRITE_CALLS_PER_SESSION:
        return {
            "status": "error",
            "message": f"Limite de {MAX_WRITE_CALLS_PER_SESSION} escritas por sessao atingido.",
        }
    _write_call_counts[sess_id] = used_writes

    if is_self_correction:
        used = _correction_counts.get(inv_id, 0) + 1
        if used > MAX_SELF_CORRECTION_ATTEMPTS:
            return {
                "status": "error",
                "message": (
                    f"Limite de {MAX_SELF_CORRECTION_ATTEMPTS} tentativas de autocorrecao "
                    "atingido nesta tarefa. Considere rollback ou revisao humana."
                ),
            }
        _correction_counts[inv_id] = used

    if len(content.encode("utf-8")) > MAX_WRITE_BYTES:
        return {"status": "error", "message": f"Conteudo excede limite de {MAX_WRITE_BYTES} bytes."}

    try:
        root, target = _validate_write_target(relative_path, tool_context)
    except Exception as exc:
        return {"status": "error", "message": str(exc)}

    # Inicializa/valida o ContextContract ANTES de gravar no disco (corrige F03)
    project_id = compute_project_id(root)
    if tool_context is not None and hasattr(tool_context, "state"):
        ctx = get_or_init_project_context(
            tool_context.state,
            str(root),
            execution_id=inv_id,
            session_id=sess_id,
        )
        project_id = ctx.get("project_id", project_id)

    rel_key = str(target.relative_to(root)).replace("\\", "/")
    old_text: str | None = target.read_text(encoding="utf-8") if target.is_file() else None
    pre_hash = _hash_text(old_text)
    post_hash = _hash_text(content)

    backup_bucket = _backups.setdefault((project_id, inv_id), {})
    if rel_key not in backup_bucket:
        backup_bucket[rel_key] = {
            "old_text": old_text,
            "pre_hash": pre_hash,
            "post_hash": post_hash,
            "root": str(root),
            "project_id": project_id,
        }
    else:
        backup_bucket[rel_key]["post_hash"] = post_hash

    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")

    record_write_operation(tool_context, str(root), rel_key)

    diff_lines = list(
        difflib.unified_diff(
            (old_text or "").splitlines(),
            content.splitlines(),
            fromfile=f"a/{rel_key}",
            tofile=f"b/{rel_key}",
            lineterm="",
        )
    )
    return {
        "status": "success",
        "path": rel_key,
        "project_id": project_id,
        "created": old_text is None,
        "diff": "\n".join(diff_lines[:80]),
        "self_correction_attempt": _correction_counts.get(inv_id, 0),
    }


def rollback_frontend_changes(
    relative_path: str = "",
    tool_context: Optional[ToolContext] = None,
) -> dict[str, Any]:
    """Reverte alteracoes feitas no projeto ativo, validando project_id e drift externo.

    Args:
        relative_path: Caminho especifico ou vazio para reverter todos os arquivos da tarefa.
        tool_context: Contexto opcional do ADK.
    """
    _, inv_id = _extract_session_and_inv(tool_context)
    try:
        root = _get_write_root(tool_context)
    except Exception as exc:
        return {"status": "error", "message": str(exc)}

    project_id = compute_project_id(root)
    backup_bucket = _backups.get((project_id, inv_id), {})
    if not backup_bucket:
        return {
            "status": "error",
            "message": "Nenhuma alteracao registrada para rollback neste projeto/tarefa.",
        }

    targets = [relative_path.replace("\\", "/")] if relative_path else list(backup_bucket.keys())
    reverted: list[str] = []

    for rel_key in targets:
        if rel_key not in backup_bucket:
            return {"status": "error", "message": f"Sem backup para '{rel_key}' nesta tarefa."}
        meta = backup_bucket[rel_key]
        if meta.get("project_id") != project_id or Path(meta.get("root", "")).resolve() != root:
            return {
                "status": "error",
                "error_code": "rollback_root_mismatch",
                "message": f"Rollback bloqueado: raiz diverge do backup de '{rel_key}'.",
            }
        target = (root / rel_key).resolve()
        if not target.is_relative_to(root):
            return {"status": "error", "message": f"Caminho invalido para rollback: '{rel_key}'."}

        current_text = target.read_text(encoding="utf-8") if target.is_file() else None
        if _hash_text(current_text) != meta.get("post_hash"):
            return {
                "status": "error",
                "error_code": "rollback_external_drift",
                "message": (
                    f"Rollback bloqueado: '{rel_key}' foi modificado externamente "
                    "apos a ultima escrita do agente."
                ),
            }

        original = meta.get("old_text")
        if original is None:
            if target.exists():
                target.unlink()
        else:
            target.write_text(original, encoding="utf-8")
        backup_bucket.pop(rel_key)
        reverted.append(rel_key)

    record_rollback_operation(tool_context, str(root), reverted)
    return {"status": "success", "reverted": reverted, "project_id": project_id}


def list_writable_files(tool_context: Optional[ToolContext] = None) -> dict[str, Any]:
    """Lista arquivos permitidos dentro da raiz de escrita autorizada."""
    try:
        root = _get_write_root(tool_context)
    except Exception as exc:
        return {"status": "error", "message": str(exc)}

    files: list[str] = []
    for p in sorted(root.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(root)
        if any(part.lower() in BLOCKED_SEGMENTS or part.lower().startswith(".env") for part in rel.parts):
            continue
        if p.suffix.lower() in ALLOWED_WRITE_EXTENSIONS:
            files.append(str(rel).replace("\\", "/"))
        if len(files) >= 50:
            break
    return {"status": "success", "root": str(root), "files": files}


def read_writable_file(
    relative_path: str, tool_context: Optional[ToolContext] = None
) -> dict[str, Any]:
    """Le um arquivo autorizado dentro da raiz de escrita autorizada."""
    try:
        root, target = _validate_write_target(relative_path, tool_context)
    except Exception as exc:
        return {"status": "error", "message": str(exc)}

    if not target.is_file():
        return {"status": "error", "message": f"Arquivo nao encontrado em ALPHA_WRITE_ROOT: '{relative_path}'."}
    return {
        "status": "success",
        "path": str(target.relative_to(root)).replace("\\", "/"),
        "content": target.read_text(encoding="utf-8", errors="replace")[:MAX_WRITE_BYTES],
    }
