"""Ferramentas de edicao controlada de frontend, diff e rollback seguro."""

from __future__ import annotations

import difflib
import os
from pathlib import Path
from typing import Any, Optional

from google.adk.tools.tool_context import ToolContext

ALLOWED_WRITE_EXTENSIONS = {".html", ".css", ".js", ".jsx", ".ts", ".tsx", ".json", ".md"}
BLOCKED_SEGMENTS = {".git", "node_modules", ".venv", "venv", "__pycache__"}
BLOCKED_FILENAMES = {".env", ".env.local", "credentials.json", "package-lock.json"}
MAX_WRITE_BYTES = 100_000
MAX_WRITE_CALLS_PER_SESSION = 12
MAX_SELF_CORRECTION_ATTEMPTS = 2

_write_call_count = 0
_backups: dict[str, dict[str, str | None]] = {}
_correction_counts: dict[str, int] = {}


def reset_write_state() -> None:
    """Reseta contadores e backups em memoria (util em testes)."""
    global _write_call_count
    _write_call_count = 0
    _backups.clear()
    _correction_counts.clear()


def _get_write_root() -> Path:
    raw = os.getenv("ALPHA_WRITE_ROOT", "").strip()
    if not raw:
        raise PermissionError(
            "ALPHA_WRITE_ROOT nao configurado. Edicao bloqueada por seguranca."
        )
    root = Path(raw).resolve()
    if not root.is_dir():
        raise FileNotFoundError(f"ALPHA_WRITE_ROOT invalido: '{root}'.")
    return root


def _validate_write_target(rel_path: str) -> tuple[Path, Path]:
    root = _get_write_root()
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
    """Cria ou atualiza um arquivo frontend autorizado em ALPHA_WRITE_ROOT com backup e diff.

    Args:
        relative_path: Caminho relativo dentro de ALPHA_WRITE_ROOT.
        content: Conteudo completo a gravar.
        is_self_correction: True se for tentativa de autocorrecao (limite de 2 por tarefa).
        tool_context: Contexto opcional do ADK.
    """
    global _write_call_count
    _write_call_count += 1
    if _write_call_count > MAX_WRITE_CALLS_PER_SESSION:
        return {
            "status": "error",
            "message": f"Limite de {MAX_WRITE_CALLS_PER_SESSION} escritas por sessao atingido.",
        }

    inv_id = str(getattr(tool_context, "invocation_id", None) or "default") if tool_context else "default"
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
        root, target = _validate_write_target(relative_path)
    except Exception as exc:
        return {"status": "error", "message": str(exc)}

    rel_key = str(target.relative_to(root)).replace("\\", "/")
    old_text: str | None = target.read_text(encoding="utf-8") if target.is_file() else None

    task_backups = _backups.setdefault(inv_id, {})
    if rel_key not in task_backups:
        task_backups[rel_key] = old_text

    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")

    from .runtime_guardrails import record_write_operation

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
        "created": old_text is None,
        "diff": "\n".join(diff_lines[:80]),
        "self_correction_attempt": _correction_counts.get(inv_id, 0),
    }


def rollback_frontend_changes(
    relative_path: str = "",
    tool_context: Optional[ToolContext] = None,
) -> dict[str, Any]:
    """Reverte alteracoes feitas em ALPHA_WRITE_ROOT na tarefa atual.

    Args:
        relative_path: Caminho especifico ou vazio para reverter todos os arquivos da tarefa.
        tool_context: Contexto opcional do ADK.
    """
    inv_id = str(getattr(tool_context, "invocation_id", None) or "default") if tool_context else "default"
    task_backups = _backups.get(inv_id, {})
    if not task_backups:
        return {"status": "error", "message": "Nenhuma alteracao registrada para rollback nesta tarefa."}

    try:
        root = _get_write_root()
    except Exception as exc:
        return {"status": "error", "message": str(exc)}

    targets = [relative_path.replace("\\", "/")] if relative_path else list(task_backups.keys())
    reverted: list[str] = []

    for rel_key in targets:
        if rel_key not in task_backups:
            return {"status": "error", "message": f"Sem backup para '{rel_key}' nesta tarefa."}
        target = (root / rel_key).resolve()
        if not target.is_relative_to(root):
            return {"status": "error", "message": f"Caminho invalido para rollback: '{rel_key}'."}
        original = task_backups.pop(rel_key)
        if original is None:
            if target.exists():
                target.unlink()
        else:
            target.write_text(original, encoding="utf-8")
        reverted.append(rel_key)

    return {"status": "success", "reverted": reverted}


def list_writable_files() -> dict[str, Any]:
    """Lista arquivos permitidos dentro de ALPHA_WRITE_ROOT."""
    try:
        root = _get_write_root()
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


def read_writable_file(relative_path: str) -> dict[str, Any]:
    """Le um arquivo autorizado dentro de ALPHA_WRITE_ROOT."""
    try:
        root, target = _validate_write_target(relative_path)
    except Exception as exc:
        return {"status": "error", "message": str(exc)}

    if not target.is_file():
        return {"status": "error", "message": f"Arquivo nao encontrado em ALPHA_WRITE_ROOT: '{relative_path}'."}
    return {
        "status": "success",
        "path": str(target.relative_to(root)).replace("\\", "/"),
        "content": target.read_text(encoding="utf-8", errors="replace")[:MAX_WRITE_BYTES],
    }
