"""Testes de seguranca e funcionamento para alpha_design_agent.tools.project_access."""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

import pytest

from alpha_design_agent.agent import root_agent
from alpha_design_agent.tools.project_access import (
    MAX_FILE_SIZE_BYTES,
    MAX_PROJECT_CALLS_PER_SESSION,
    inspect_project_stack,
    list_project_structure,
    read_project_file,
    reset_project_access_limits,
    search_project_code,
)


@pytest.fixture()
def sample_frontend_project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Cria um projeto frontend temporario e configura ALPHA_WORKSPACE_ROOT."""
    proj = tmp_path / "frontend_app"
    proj.mkdir()

    (proj / "src" / "components").mkdir(parents=True)
    (proj / "src" / "styles").mkdir(parents=True)
    (proj / ".git").mkdir()
    (proj / "node_modules" / "react").mkdir(parents=True)
    (proj / ".venv").mkdir()

    (proj / "package.json").write_text(
        json.dumps(
            {
                "name": "sample-app",
                "dependencies": {
                    "react": "^19.0.0",
                    "next": "^15.0.0",
                    "@radix-ui/react-dialog": "^1.0.0",
                    "lucide-react": "^0.400.0",
                },
                "devDependencies": {
                    "typescript": "^5.7.0",
                    "tailwindcss": "^4.0.0",
                },
            }
        ),
        encoding="utf-8",
    )
    (proj / "tsconfig.json").write_text("{}", encoding="utf-8")
    (proj / "components.json").write_text("{}", encoding="utf-8")

    (proj / "src" / "components" / "Button.tsx").write_text(
        "import React from 'react';\n"
        "export function Button({ label }: { label: string }) {\n"
        "  return <button className='btn-primary'>{label}</button>;\n"
        "}\n",
        encoding="utf-8",
    )
    (proj / "src" / "styles" / "theme.css").write_text(
        ".btn-primary { color: #ffffff; background: #111827; }\n",
        encoding="utf-8",
    )

    # Arquivos e diretorios sensiveis que devem ser bloqueados
    (proj / ".env").write_text("API_SECRET=supersecret\n", encoding="utf-8")
    (proj / ".env.local").write_text("TOKEN=12345\n", encoding="utf-8")
    (proj / "credentials.json").write_text('{"key": "secret"}', encoding="utf-8")
    (proj / "private.key").write_text("PRIVATE KEY", encoding="utf-8")
    (proj / ".git" / "config").write_text("[core]\n", encoding="utf-8")
    (proj / "node_modules" / "react" / "index.js").write_text("module.exports = {};", encoding="utf-8")
    (proj / ".venv" / "pyvenv.cfg").write_text("home = C:\\Python", encoding="utf-8")

    # Arquivo fora do workspace autorizado
    outside = tmp_path / "outside_secret.txt"
    outside.write_text("TOP SECRET OUTSIDE", encoding="utf-8")

    monkeypatch.setenv("ALPHA_WORKSPACE_ROOT", str(proj))
    reset_project_access_limits()
    return proj


def test_missing_workspace_root_returns_error(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("ALPHA_WORKSPACE_ROOT", raising=False)
    reset_project_access_limits()
    res = list_project_structure()
    assert res["status"] == "error"
    assert "ALPHA_WORKSPACE_ROOT" in res["message"]


def test_list_project_structure_hides_blocked_entries(sample_frontend_project: Path) -> None:
    res = list_project_structure(max_depth=4)
    assert res["status"] == "success"
    paths = {e["path"] for e in res["entries"]}
    assert "src/components/Button.tsx" in paths
    assert "package.json" in paths
    assert ".env" not in paths
    assert ".env.local" not in paths
    assert "credentials.json" not in paths
    assert "private.key" not in paths
    assert not any(p.startswith(".git") for p in paths)
    assert not any(p.startswith("node_modules") for p in paths)
    assert not any(p.startswith(".venv") for p in paths)


def test_read_project_file_success_and_untrusted_notice(sample_frontend_project: Path) -> None:
    res = read_project_file("src/components/Button.tsx", start_line=1, end_line=10)
    assert res["status"] == "success"
    assert "export function Button" in res["content"]
    assert "DADOS NAO CONFIAVEIS" in res["untrusted_data_notice"]


def test_search_project_code_finds_component_and_css(sample_frontend_project: Path) -> None:
    res = search_project_code("btn-primary")
    assert res["status"] == "success"
    assert res["count"] == 2
    found_files = {m["file_path"] for m in res["matches"]}
    assert found_files == {"src/components/Button.tsx", "src/styles/theme.css"}


def test_inspect_project_stack_identifies_frameworks_and_ds(sample_frontend_project: Path) -> None:
    res = inspect_project_stack()
    assert res["status"] == "success"
    assert "React" in res["frameworks"]
    assert "Next.js" in res["frameworks"]
    assert "TypeScript" in res["frameworks"]
    assert "Tailwind CSS" in res["design_systems"]
    assert "Radix UI" in res["design_systems"]
    assert "shadcn/ui" in res["design_systems"]


@pytest.mark.parametrize(
    "blocked_path",
    [
        "../outside_secret.txt",
        "src/../../outside_secret.txt",
        ".env",
        ".env.local",
        "credentials.json",
        "private.key",
        ".git/config",
        "node_modules/react/index.js",
        ".venv/pyvenv.cfg",
    ],
)
def test_blocks_traversal_and_sensitive_files(
    sample_frontend_project: Path, blocked_path: str
) -> None:
    res = read_project_file(blocked_path)
    assert res["status"] == "error"


def test_blocks_absolute_path_outside_root(
    sample_frontend_project: Path, tmp_path: Path
) -> None:
    outside = tmp_path / "outside_secret.txt"
    res = read_project_file(str(outside))
    assert res["status"] == "error"


def test_blocks_windows_junction_and_symlink_escape(
    sample_frontend_project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    linked_dir = sample_frontend_project / "linked_outside"
    linked_dir.mkdir()
    (linked_dir / "secret.txt").write_text("SECRET", encoding="utf-8")

    orig_isjunction = getattr(os.path, "isjunction", None)

    def fake_isjunction(path: object) -> bool:
        if Path(str(path)).name == "linked_outside":
            return True
        return bool(orig_isjunction(path)) if callable(orig_isjunction) else False

    monkeypatch.setattr(os.path, "isjunction", fake_isjunction, raising=False)

    res_read = read_project_file("linked_outside/secret.txt")
    assert res_read["status"] == "error"
    assert "junction" in res_read["message"].lower()

    res_list = list_project_structure()
    assert res_list["status"] == "success"
    assert not any(e["path"].startswith("linked_outside") for e in res_list["entries"])


def test_enforces_file_size_limit(sample_frontend_project: Path) -> None:
    big_file = sample_frontend_project / "src" / "huge.ts"
    big_file.write_text("a" * (MAX_FILE_SIZE_BYTES + 100), encoding="utf-8")
    res = read_project_file("src/huge.ts")
    assert res["status"] == "error"
    assert "limite" in res["message"].lower()


def test_enforces_session_call_limit(sample_frontend_project: Path) -> None:
    for _ in range(MAX_PROJECT_CALLS_PER_SESSION):
        res = list_project_structure(max_depth=1, max_entries=5)
        assert res["status"] == "success"

    over_limit = list_project_structure()
    assert over_limit["status"] == "error"
    assert "limite" in over_limit["message"].lower()


def test_tools_registered_on_root_agent() -> None:
    tool_names = {getattr(t, "__name__", str(t)) for t in root_agent.tools}
    assert {
        "list_project_structure",
        "read_project_file",
        "search_project_code",
        "inspect_project_stack",
    }.issubset(tool_names)
