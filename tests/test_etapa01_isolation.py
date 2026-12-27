"""Testes comportamentais da Etapa 01 (M1): isolamento real de projetos A/B (T01-T09)."""

from __future__ import annotations

from pathlib import Path

from alpha_design_agent.tools import (
    get_or_init_project_context,
    inspect_project_stack,
    list_project_structure,
    read_project_file,
    reset_project_access_limits,
    reset_write_state,
    search_project_code,
    start_local_preview,
    stop_local_preview,
    write_frontend_file,
)


def _make_projects(tmp_path: Path) -> tuple[Path, Path]:
    proj_a = tmp_path / "proj_a_reserva"
    proj_b = tmp_path / "proj_b_vertice"
    proj_a.mkdir()
    proj_b.mkdir()
    (proj_a / "package.json").write_text('{"dependencies":{"react":"18.0.0"}}', encoding="utf-8")
    (proj_a / "src").mkdir()
    (proj_a / "src" / "Hero.jsx").write_text("export default function Hero(){return <h1>PROJETO_A</h1>}", encoding="utf-8")
    (proj_b / "index.html").write_text("<html><body><h1>PROJETO_B</h1></body></html>", encoding="utf-8")
    (proj_b / "styles.css").write_text("body { color: #111; } /* TOKEN_B */", encoding="utf-8")
    return proj_a, proj_b


def test_t01_audit_reads_project_a_without_write_permission(tmp_path: Path, monkeypatch) -> None:
    """T01: Auditoria le projeto A corretamente, sem permissao de escrita."""
    reset_project_access_limits()
    reset_write_state()
    proj_a, _ = _make_projects(tmp_path)
    monkeypatch.setenv("ALPHA_WORKSPACE_ROOT", str(proj_a))
    monkeypatch.delenv("ALPHA_WRITE_ROOT", raising=False)

    res = read_project_file("src/Hero.jsx")
    assert res["status"] == "success"
    assert "PROJETO_A" in res["content"]
    assert write_frontend_file("index.html", "<h1>fail</h1>")["status"] == "error"


def test_t02_t03_dev_reads_writes_searches_and_inspects_project_b_only(tmp_path: Path, monkeypatch) -> None:
    """T02/T03: Com active_project_context em B, todas as ferramentas ignoram ALPHA_WORKSPACE_ROOT (A)."""
    reset_project_access_limits()
    reset_write_state()
    proj_a, proj_b = _make_projects(tmp_path)
    monkeypatch.setenv("ALPHA_WORKSPACE_ROOT", str(proj_a))
    monkeypatch.setenv("ALPHA_WRITE_ROOT", str(proj_b))

    class Ctx:
        def __init__(self, root: Path) -> None:
            self.state: dict = {}
            self.invocation_id = "inv-b"
            get_or_init_project_context(self.state, str(root))

    ctx = Ctx(proj_b)

    listed = list_project_structure(".", tool_context=ctx)
    assert listed["status"] == "success"
    names = [e["path"] for e in listed["entries"]]
    assert "index.html" in names and "src/Hero.jsx" not in names

    # Nao encontra Hero.jsx (do projeto A)
    assert read_project_file("src/Hero.jsx", tool_context=ctx)["status"] == "error"
    assert "PROJETO_B" in read_project_file("index.html", tool_context=ctx)["content"]

    search = search_project_code("TOKEN_B", tool_context=ctx)
    assert search["status"] == "success" and search["count"] >= 1

    stack = inspect_project_stack(tool_context=ctx)
    assert stack["status"] == "success"
    assert "React" not in stack["frameworks"]

    w = write_frontend_file("index.html", "<html><body><h1>PROJETO_B_V2</h1></body></html>", tool_context=ctx)
    assert w["status"] == "success"
    assert "PROJETO_B_V2" in (proj_b / "index.html").read_text(encoding="utf-8")
    assert "PROJETO_A" in (proj_a / "src" / "Hero.jsx").read_text(encoding="utf-8")


def test_t04_preview_serves_only_authorized_project(tmp_path: Path, monkeypatch) -> None:
    """T04: Preview local serve exclusivamente ALPHA_WRITE_ROOT."""
    import urllib.request

    proj_a, proj_b = _make_projects(tmp_path)
    monkeypatch.setenv("ALPHA_WORKSPACE_ROOT", str(proj_a))
    monkeypatch.setenv("ALPHA_WRITE_ROOT", str(proj_b))

    started = start_local_preview(port=8135)
    assert started["status"] == "success"
    try:
        with urllib.request.urlopen(started["url"], timeout=3) as resp:
            body = resp.read().decode("utf-8")
        assert "PROJETO_B" in body and "PROJETO_A" not in body
    finally:
        stop_local_preview()


def test_t05_t06_t07_continuity_switch_and_session_isolation(tmp_path: Path, monkeypatch) -> None:
    """T05-T07: Continuidade preserva contexto; troca invalida evidencias; sessoes sao isoladas."""
    proj_a, proj_b = _make_projects(tmp_path)
    state_s1: dict = {}
    state_s2: dict = {}

    ctx1 = get_or_init_project_context(state_s1, str(proj_a))
    ctx1["last_write_seq"] = 3
    ctx1["last_validated_seq"] = 3
    ctx1["last_render_healthy"] = True

    # T05: mesma raiz mantem contexto
    same = get_or_init_project_context(state_s1, str(proj_a))
    assert same["last_write_seq"] == 3

    # T06: troca de projeto invalida evidencias anteriores
    switched = get_or_init_project_context(state_s1, str(proj_b))
    assert switched["last_write_seq"] == 0
    assert switched["last_render_healthy"] is None

    # T07: sessao 2 permanece independente
    ctx2 = get_or_init_project_context(state_s2, str(proj_a))
    assert ctx2["last_write_seq"] == 0


def test_t08_t09_security_and_ambiguity_block(tmp_path: Path, monkeypatch) -> None:
    """T08/T09: Bloqueia traversal fora do projeto ativo e escrita sem ALPHA_WRITE_ROOT."""
    reset_project_access_limits()
    reset_write_state()
    proj_a, proj_b = _make_projects(tmp_path)
    monkeypatch.setenv("ALPHA_WORKSPACE_ROOT", str(proj_a))
    monkeypatch.setenv("ALPHA_WRITE_ROOT", str(proj_b))

    class Ctx:
        def __init__(self, root: Path) -> None:
            self.state: dict = {}
            self.invocation_id = "inv-sec"
            get_or_init_project_context(self.state, str(root))

    ctx = Ctx(proj_b)
    assert read_project_file("../proj_a_reserva/src/Hero.jsx", tool_context=ctx)["status"] == "error"
    assert write_frontend_file("../proj_a_reserva/hack.html", "x", tool_context=ctx)["status"] == "error"

    monkeypatch.delenv("ALPHA_WRITE_ROOT", raising=False)
    assert write_frontend_file("index.html", "<h1>no</h1>", tool_context=ctx)["status"] == "error"
