"""Carregador sob demanda de skills especializadas para o Alpha Design Agent."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Optional

from google.adk.agents.callback_context import CallbackContext
from google.adk.models.llm_request import LlmRequest
from google.adk.models.llm_response import LlmResponse
from google.adk.tools.tool_context import ToolContext
from google.genai import types as genai_types

SKILLS_DIR = Path(__file__).resolve().parent.parent / "skills"
ALLOWED_SKILLS = {"auditoria-frontend", "pesquisa-referencias"}
ALLOWED_KNOWLEDGE_TOPICS = {
    "direcao-arte-composicao",
    "ux-estrategica-interacao",
    "engenharia-frontend",
}
LOADED_SKILLS_STATE_KEY = "loaded_skills"
LOADED_KNOWLEDGE_STATE_KEY = "loaded_knowledge"
MAX_KNOWLEDGE_PER_TASK = 2

_RESEARCH_ACTIONS = (
    "pesquisa",
    "pesquise",
    "busque",
    "benchmark",
    "referencia",
    "referências",
    "concorrente",
    "concorrentes",
    "mercado",
    "melhores praticas",
    "melhores práticas",
    "investigue",
    "descoberta",
    "compare com outros",
    "estude",
    "leia a documentacao",
    "leia a documentação",
    "url",
    "http://",
    "https://",
)

_DEV_ACTIONS = (
    "edite",
    "alterar",
    "altere",
    "implemente",
    "crie o arquivo",
    "preview",
    "rollback",
    "demo_frontend",
)

TOOL_PROFILES: dict[str, set[str]] = {
    "research": {
        "search_web_references",
        "fetch_page_content",
        "record_research_reference",
        "inspect_page_with_playwright",
        "analyze_screenshot",
        "load_skill",
        "load_knowledge",
    },
    "audit": {
        "get_uiux_audit_checklist",
        "load_skill",
        "load_knowledge",
        "inspect_page_with_playwright",
        "analyze_screenshot",
        "list_project_structure",
        "read_project_file",
        "search_project_code",
        "inspect_project_stack",
    },
    "dev": {
        "list_writable_files",
        "read_writable_file",
        "write_frontend_file",
        "rollback_frontend_changes",
        "start_local_preview",
        "stop_local_preview",
        "inspect_page_with_playwright",
        "analyze_screenshot",
    },
}

_FRONTEND_TOOLS = {
    "inspect_page_with_playwright",
    "analyze_screenshot",
    "read_project_file",
    "inspect_project_stack",
    "get_uiux_audit_checklist",
}
_AUDIT_ACTIONS = ("auditoria", "audite", "analise", "avalie", "revisao", "revisão", "diagnostico", "diagnóstico")
_AUDIT_TARGETS = (
    "hero",
    "ui",
    "ux",
    "frontend",
    "componente",
    "layout",
    "pagina",
    "página",
    "interface",
    ".jsx",
    ".tsx",
    ".css",
    ".html",
    "reserva",
    "projeto",
    "stack",
    "codigo",
    "código",
)


def load_skill(
    skill_name: str,
    include_examples: bool = False,
    tool_context: Optional[ToolContext] = None,
) -> dict[str, Any]:
    """Carrega instrucoes especializadas de uma skill autorizada sob demanda.

    Args:
        skill_name: Nome da skill (ex.: 'auditoria-frontend').
        include_examples: Se True, inclui exemplos de analises boas e ruins.
        tool_context: Contexto opcional injetado pelo ADK para evitar duplicacao.
    """
    key = skill_name.strip().lower()
    if key not in ALLOWED_SKILLS:
        return {
            "status": "error",
            "message": f"Skill '{skill_name}' nao autorizada ou inexistente. Disponiveis: {', '.join(sorted(ALLOWED_SKILLS))}.",
        }

    if tool_context is not None and not include_examples:
        inv_id = str(getattr(tool_context, "invocation_id", None) or "default")
        record = tool_context.state.get(LOADED_SKILLS_STATE_KEY)
        if (
            isinstance(record, dict)
            and record.get("invocation_id") == inv_id
            and key in (record.get("skills") or [])
        ):
            return {
                "status": "success",
                "skill": key,
                "already_active": True,
                "message": "Skill ja ativa no contexto desta tarefa; siga as instrucoes ja injetadas.",
            }

    skill_path = (SKILLS_DIR / key / "SKILL.md").resolve()
    if not skill_path.is_relative_to(SKILLS_DIR.resolve()) or not skill_path.is_file():
        return {"status": "error", "message": f"Arquivo SKILL.md nao encontrado para '{key}'."}

    result: dict[str, Any] = {
        "status": "success",
        "skill": key,
        "instructions": skill_path.read_text(encoding="utf-8"),
    }

    if include_examples:
        examples_path = (SKILLS_DIR / key / "exemplos.md").resolve()
        if examples_path.is_relative_to(SKILLS_DIR.resolve()) and examples_path.is_file():
            result["examples"] = examples_path.read_text(encoding="utf-8")

    return result


def _should_activate_auditoria_frontend(llm_request: LlmRequest) -> bool:
    """Detecta auditoria frontend por uso de ferramentas frontend ou intencao combinada."""
    user_texts: list[str] = []
    for content in getattr(llm_request, "contents", []) or []:
        for part in getattr(content, "parts", []) or []:
            fc = getattr(part, "function_call", None)
            fr = getattr(part, "function_response", None)
            if fc and getattr(fc, "name", None) in _FRONTEND_TOOLS:
                return True
            if fr and getattr(fr, "name", None) in _FRONTEND_TOOLS:
                return True
            text = getattr(part, "text", None)
            if text and getattr(content, "role", None) == "user" and not text.startswith("[SISTEMA -"):
                user_texts.append(text.lower())

    combined = "\n".join(user_texts)
    has_action = any(a in combined for a in _AUDIT_ACTIONS)
    has_target = any(t in combined for t in _AUDIT_TARGETS)
    return has_action and has_target


def _should_activate_pesquisa_referencias(llm_request: LlmRequest) -> bool:
    """Detecta tarefa de pesquisa de referencias por uso de busca web ou intencao."""
    user_texts: list[str] = []
    for content in getattr(llm_request, "contents", []) or []:
        for part in getattr(content, "parts", []) or []:
            fc = getattr(part, "function_call", None)
            fr = getattr(part, "function_response", None)
            if fc and getattr(fc, "name", None) == "search_web_references":
                return True
            if fr and getattr(fr, "name", None) == "search_web_references":
                return True
            text = getattr(part, "text", None)
            if text and getattr(content, "role", None) == "user" and not text.startswith("[SISTEMA -"):
                user_texts.append(text.lower())

    combined = "\n".join(user_texts)
    return any(a in combined for a in _RESEARCH_ACTIONS)


def inject_skill_context_callback(
    callback_context: CallbackContext, llm_request: LlmRequest
) -> Optional[LlmResponse]:
    """Injeta automaticamente skills pertinentes uma unica vez por tarefa."""
    inv_id = str(getattr(callback_context, "invocation_id", None) or "default")
    record = callback_context.state.get(LOADED_SKILLS_STATE_KEY)
    active_skills: list[str] = []
    if isinstance(record, dict) and record.get("invocation_id") == inv_id:
        active_skills = list(record.get("skills") or [])

    candidates: list[tuple[str, bool]] = [
        ("auditoria-frontend", _should_activate_auditoria_frontend(llm_request)),
        ("pesquisa-referencias", _should_activate_pesquisa_referencias(llm_request)),
    ]

    updated = False
    for skill_name, should_load in candidates:
        if skill_name in active_skills or not should_load:
            continue
        skill_data = load_skill(skill_name, include_examples=False)
        if skill_data.get("status") != "success":
            continue
        llm_request.contents.append(
            genai_types.Content(
                role="user",
                parts=[
                    genai_types.Part(
                        text=(
                            f"[SISTEMA - SKILL ATIVA: {skill_name}]\n"
                            f"{skill_data['instructions']}"
                        )
                    )
                ],
            )
        )
        active_skills.append(skill_name)
        updated = True

    if updated:
        callback_context.state[LOADED_SKILLS_STATE_KEY] = {
            "invocation_id": inv_id,
            "skills": active_skills,
        }
    return None


def select_active_profiles(llm_request: LlmRequest) -> set[str]:
    """Determina perfis de ferramentas pertinentes ao pedido atual."""
    profiles: set[str] = set()
    if _should_activate_pesquisa_referencias(llm_request):
        profiles.add("research")
    if _should_activate_auditoria_frontend(llm_request):
        profiles.add("audit")

    user_texts: list[str] = []
    for content in getattr(llm_request, "contents", []) or []:
        for part in getattr(content, "parts", []) or []:
            text = getattr(part, "text", None)
            if text and getattr(content, "role", None) == "user" and not text.startswith("[SISTEMA -"):
                user_texts.append(text.lower())
    combined = "\n".join(user_texts)
    if any(tok in combined for tok in _DEV_ACTIONS):
        profiles.add("dev")
    return profiles


def apply_tool_profile_callback(llm_request: LlmRequest) -> set[str]:
    """Filtra tools_dict e config.tools no LlmRequest conforme os perfis ativos."""
    profiles = select_active_profiles(llm_request)
    if not profiles:
        # Modo conceitual: remove ferramentas desnecessarias
        allowed: set[str] = set()
    else:
        allowed = set()
        for p in profiles:
            allowed.update(TOOL_PROFILES.get(p, set()))

    if getattr(llm_request, "tools_dict", None):
        llm_request.tools_dict = {
            name: tool for name, tool in llm_request.tools_dict.items() if name in allowed
        }

    cfg = getattr(llm_request, "config", None)
    if cfg is not None and getattr(cfg, "tools", None):
        filtered_tools = []
        for tool_obj in cfg.tools:
            fdecls = getattr(tool_obj, "function_declarations", None)
            if fdecls is not None:
                kept = [fd for fd in fdecls if getattr(fd, "name", None) in allowed]
                if kept:
                    tool_obj.function_declarations = kept
                    filtered_tools.append(tool_obj)
            else:
                filtered_tools.append(tool_obj)
        cfg.tools = filtered_tools

    return allowed


def load_knowledge(
    topics: list[str],
    tool_context: Optional[ToolContext] = None,
) -> dict[str, Any]:
    """Carrega modulos especializados de conhecimento sob demanda (max 2 por tarefa).

    Args:
        topics: Lista de topicos ('direcao-arte-composicao',
            'ux-estrategica-interacao', 'engenharia-frontend').
        tool_context: Contexto opcional do ADK para deduplicacao e limite por tarefa.
    """
    if not topics:
        return {
            "status": "error",
            "message": f"Informe ao menos um topico. Disponiveis: {', '.join(sorted(ALLOWED_KNOWLEDGE_TOPICS))}.",
        }

    refs_dir = (SKILLS_DIR / "auditoria-frontend" / "refs").resolve()
    inv_id = str(getattr(tool_context, "invocation_id", None) or "default") if tool_context else "default"
    already_loaded: list[str] = []
    if tool_context is not None:
        rec = tool_context.state.get(LOADED_KNOWLEDGE_STATE_KEY)
        if isinstance(rec, dict) and rec.get("invocation_id") == inv_id:
            already_loaded = list(rec.get("topics") or [])

    loaded_modules: dict[str, str] = {}
    skipped_duplicates: list[str] = []

    for raw in topics:
        key = raw.strip().lower()
        if key not in ALLOWED_KNOWLEDGE_TOPICS:
            return {
                "status": "error",
                "message": f"Topico '{raw}' nao autorizado. Disponiveis: {', '.join(sorted(ALLOWED_KNOWLEDGE_TOPICS))}.",
            }
        if key in already_loaded or key in loaded_modules:
            skipped_duplicates.append(key)
            continue
        if len(already_loaded) + len(loaded_modules) >= MAX_KNOWLEDGE_PER_TASK:
            return {
                "status": "error",
                "message": f"Limite de {MAX_KNOWLEDGE_PER_TASK} modulos de conhecimento por tarefa atingido.",
                "loaded_so_far": list(loaded_modules.keys()),
            }
        target = (refs_dir / f"{key}.md").resolve()
        if not target.is_relative_to(refs_dir) or not target.is_file():
            return {"status": "error", "message": f"Modulo '{key}' nao encontrado."}
        loaded_modules[key] = target.read_text(encoding="utf-8")

    if tool_context is not None and loaded_modules:
        tool_context.state[LOADED_KNOWLEDGE_STATE_KEY] = {
            "invocation_id": inv_id,
            "topics": already_loaded + list(loaded_modules.keys()),
        }

    return {
        "status": "success",
        "modules": loaded_modules,
        "skipped_duplicates": skipped_duplicates,
    }
