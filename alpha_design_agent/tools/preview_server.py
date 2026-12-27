"""Servidor de preview local seguro, restrito a 127.0.0.1 e com ownership por projeto/sessao."""

from __future__ import annotations

import functools
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Optional

from google.adk.tools.tool_context import ToolContext

from .project_write import _get_write_root
from .runtime_guardrails import (
    ACTIVE_PROJECT_KEY,
    check_static_frontend_compatibility,
    compute_project_id,
)

ALLOWED_PORT_MIN = 8100
ALLOWED_PORT_MAX = 8199

_server: ThreadingHTTPServer | None = None
_thread: threading.Thread | None = None
_active_port: int | None = None
_server_owner: dict[str, Any] | None = None


class _QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, format: str, *args: Any) -> None:
        return None


def _resolve_caller_identity(tool_context: Optional[ToolContext], root: Any) -> dict[str, str]:
    sess_id = "default"
    task_id = "default"
    if tool_context is not None:
        session = getattr(tool_context, "session", None)
        sess_id = str(getattr(session, "id", None) or getattr(tool_context, "invocation_id", None) or "default")
        if hasattr(tool_context, "state"):
            ctx = tool_context.state.get(ACTIVE_PROJECT_KEY)
            if isinstance(ctx, dict):
                task_id = str(ctx.get("task_id") or "default")
    return {
        "project_id": compute_project_id(root),
        "session_id": sess_id,
        "task_id": task_id,
        "root": str(root),
    }


def start_local_preview(
    port: int = 8120, tool_context: Optional[ToolContext] = None
) -> dict[str, Any]:
    """Inicia servidor HTTP estatico em 127.0.0.1 servindo apenas o projeto autorizado.

    Args:
        port: Porta local entre 8100 e 8199 (padrao 8120).
        tool_context: Contexto opcional do ADK para validacao de ownership.
    """
    global _server, _thread, _active_port, _server_owner

    if not (ALLOWED_PORT_MIN <= port <= ALLOWED_PORT_MAX):
        return {
            "status": "error",
            "message": f"Porta {port} fora do intervalo permitido ({ALLOWED_PORT_MIN}-{ALLOWED_PORT_MAX}).",
        }

    try:
        root = _get_write_root(tool_context)
    except Exception as exc:
        return {"status": "error", "message": str(exc)}

    caller = _resolve_caller_identity(tool_context, root)

    if _server is not None and _server_owner is not None:
        if (
            _server_owner["project_id"] != caller["project_id"]
            or _server_owner["session_id"] != caller["session_id"]
        ):
            return {
                "status": "error",
                "error_code": "preview_owner_conflict",
                "message": (
                    f"Preview ja pertence a outro projeto/sessao "
                    f"(owner={_server_owner['project_id']}, caller={caller['project_id']})."
                ),
            }
        return {
            "status": "success",
            "already_running": True,
            "url": f"http://127.0.0.1:{_active_port}/",
            "port": _active_port,
            "owner": dict(_server_owner),
        }

    compat = check_static_frontend_compatibility(root)
    if not compat["compatible"]:
        return {
            "status": "error",
            "error_code": "incompatible_static_build",
            "message": "Projeto incompativel com preview estatico: " + " | ".join(compat["issues"]),
            "issues": compat["issues"],
        }

    handler = functools.partial(_QuietHandler, directory=str(root))
    try:
        _server = ThreadingHTTPServer(("127.0.0.1", port), handler)
    except OSError as exc:
        return {"status": "error", "message": f"Falha ao abrir porta {port}: {exc}"}

    _active_port = port
    _server_owner = caller
    _thread = threading.Thread(target=_server.serve_forever, daemon=True)
    _thread.start()

    return {
        "status": "success",
        "already_running": False,
        "url": f"http://127.0.0.1:{port}/",
        "port": port,
        "root": str(root),
        "owner": dict(_server_owner),
    }


def stop_local_preview(tool_context: Optional[ToolContext] = None) -> dict[str, Any]:
    """Encerra o servidor de preview local ativo, respeitando ownership quando informado."""
    global _server, _thread, _active_port, _server_owner

    if _server is None:
        return {"status": "success", "message": "Nenhum servidor de preview ativo."}

    if tool_context is not None and _server_owner is not None:
        try:
            root = _get_write_root(tool_context)
            caller = _resolve_caller_identity(tool_context, root)
            if (
                _server_owner["project_id"] != caller["project_id"]
                or _server_owner["session_id"] != caller["session_id"]
            ):
                return {
                    "status": "error",
                    "error_code": "preview_owner_conflict",
                    "message": "Nao autorizado a encerrar preview de outro projeto/sessao.",
                }
        except Exception:
            return {
                "status": "error",
                "error_code": "preview_owner_conflict",
                "message": "Nao autorizado a encerrar preview sem identidade compativel.",
            }

    _server.shutdown()
    _server.server_close()
    _server = None
    _thread = None
    stopped_port = _active_port
    _active_port = None
    _server_owner = None
    return {"status": "success", "stopped_port": stopped_port}
