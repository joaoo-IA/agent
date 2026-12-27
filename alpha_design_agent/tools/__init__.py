"""Ferramentas do Alpha Design Agent."""

from .browser_playwright import inspect_page_with_playwright, reset_browser_limits
from .document_reader import fetch_page_content, reset_document_limits
from .investigation_state import (
    get_or_init_investigation,
    record_investigation_operation,
    transition_investigation_state,
)
from .preview_server import start_local_preview, stop_local_preview
from .project_access import (
    inspect_project_stack,
    list_project_structure,
    read_project_file,
    reset_project_access_limits,
    search_project_code,
)
from .project_write import (
    list_writable_files,
    read_writable_file,
    reset_write_state,
    rollback_frontend_changes,
    write_frontend_file,
)
from .research_registry import (
    PENDING_EVIDENCE_KEY,
    inject_recovered_evidence_callback,
    is_safe_public_url,
    record_research_reference,
    verify_research_evidence_callback,
)
from .runtime_guardrails import (
    ContextContract,
    check_static_frontend_compatibility,
    compute_project_id,
    compute_snapshot_hash,
    get_or_init_project_context,
    validate_context_contract,
    verify_delivery_claims_callback,
)
from .skills_loader import (
    apply_tool_profile_callback,
    inject_skill_context_callback,
    load_knowledge,
    load_skill,
)
from .vision_analysis import (
    analyze_screenshot,
    inject_pending_images_callback,
    reset_vision_limits,
    verify_visual_evidence_callback,
)
from .web_search import reset_search_state, search_web_references

__all__ = [
    "ContextContract",
    "analyze_screenshot",
    "apply_tool_profile_callback",
    "check_static_frontend_compatibility",
    "compute_project_id",
    "compute_snapshot_hash",
    "fetch_page_content",
    "get_or_init_project_context",
    "validate_context_contract",
    "inject_pending_images_callback",
    "inject_recovered_evidence_callback",
    "inject_skill_context_callback",
    "inspect_page_with_playwright",
    "inspect_project_stack",
    "is_safe_public_url",
    "list_project_structure",
    "list_writable_files",
    "load_knowledge",
    "load_skill",
    "read_project_file",
    "read_writable_file",
    "record_research_reference",
    "reset_browser_limits",
    "reset_document_limits",
    "reset_project_access_limits",
    "reset_search_state",
    "reset_vision_limits",
    "reset_write_state",
    "rollback_frontend_changes",
    "search_project_code",
    "search_web_references",
    "start_local_preview",
    "stop_local_preview",
    "verify_delivery_claims_callback",
    "verify_research_evidence_callback",
    "verify_visual_evidence_callback",
    "write_frontend_file",
]
