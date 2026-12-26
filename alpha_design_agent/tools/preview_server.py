"""Servidor de preview local seguro, restrito a 127.0.0.1 e ALPHA_WRITE_ROOT."""

from __future__ import annotations

import functools
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

from .project_write import _get_write_root
from .runtime_guardrails import check_static_frontend_compatibility

ALLOWED_PORT_MIN = 8100
ALLOWED_PORT_MAX = 8199

_server: ThreadingHTTPServer | None = None
_thread: threading.Thread | None = None
_active_port: int | None = None


class _QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, format: str, *args: Any) -> None:
        return None


def start_local_preview(port: int = 8120) -> dict[str, Any]:
    """Inicia servidor HTTP estatico em 127.0.0.1 servindo apenas ALPHA_WRITE_ROOT.

    Args:
        port: Porta local entre 8100 e 8199 (padrao 8120).
    """
    global _server, _thread, _active_port

    if not (ALLOWED_PORT_MIN <= port <= ALLOWED_PORT_MAX):
        return {
            "status": "error",
            "message": f"Porta {port} fora do intervalo permitido ({ALLOWED_PORT_MIN}-{ALLOWED_PORT_MAX}).",
        }

    if _server is not None:
        return {
            "status": "success",
            "already_running": True,
            "url": f"http://127.0.0.1:{_active_port}/",
            "port": _active_port,
        }

    try:
        root = _get_write_root()
    except Exception as exc:
        return {"status": "error", "message": str(exc)}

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
    _thread = threading.Thread(target=_server.serve_forever, daemon=True)
    _thread.start()

    return {
        "status": "success",
        "already_running": False,
        "url": f"http://127.0.0.1:{port}/",
        "port": port,
        "root": str(root),
    }


def stop_local_preview() -> dict[str, Any]:
    """Encerra o servidor de preview local ativo."""
    global _server, _thread, _active_port

    if _server is None:
        return {"status": "success", "message": "Nenhum servidor de preview ativo."}

    _server.shutdown()
    _server.server_close()
    _server = None
    _thread = None
    stopped_port = _active_port
    _active_port = None
    return {"status": "success", "stopped_port": stopped_port}
