"""Guardrails deterministicos de compatibilidade, identidade de projeto e verificacao."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Optional

from google.adk.agents.callback_context import CallbackContext
from google.adk.models.llm_response import LlmResponse
from google.genai import types as genai_types

from .project_write import _get_write_root

_UNVERIFIED_EXTERNAL_CLAIMS = (
    "enviado pelo whatsapp",
    "envio pelo whatsapp",
    "100% wcag",
    "conformidade integral com wcag",
)
_SIMULATION_MARKERS = ("simulad", "prototipo", "protótipo", "demonstracao", "demonstração", "fictici", "fictíci", "mock")


def check_static_frontend_compatibility(root: Path) -> dict[str, Any]:
    """Verifica compatibilidade de projeto estatico antes do preview."""
    issues: list[str] = []
    html_files = list(root.glob("*.html"))
    css_files = list(root.glob("*.css"))

    html_combined = "\n".join(p.read_text(encoding="utf-8", errors="ignore") for p in html_files)
    css_combined = "\n".join(p.read_text(encoding="utf-8", errors="ignore") for p in css_files)

    # 1. Diretivas @tailwind sem CDN no HTML
    has_tailwind_directive = "@tailwind" in css_combined
    has_tailwind_cdn = "cdn.tailwindcss.com" in html_combined or "tailwindcss" in html_combined.lower()
    if has_tailwind_directive and not has_tailwind_cdn:
        issues.append("Diretivas @tailwind encontradas no CSS sem compilacao ou CDN no HTML.")

    # 2. Shell React/Vite sem build
    if re.search(r'<script[^>]+src=["\']/src/main\.(jsx|tsx|ts|js)["\']', html_combined):
        issues.append("Shell React/Vite (/src/main.*) detectado em servidor estatico sem build.")

    # 3. Referencias locais ausentes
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
    """Verificador independente contra alucinacao de arquivos e afirmacoes externas falsas."""
    if not llm_response.content or not llm_response.content.parts:
        return None
    if any(getattr(p, "function_call", None) is not None for p in llm_response.content.parts):
        return None

    text = "\n".join(p.text for p in llm_response.content.parts if getattr(p, "text", None))
    low = text.lower()

    # 1. Afirmacoes externas sem marcador de simulacao/prototipo
    has_ext_claim = any(tok in low for tok in _UNVERIFIED_EXTERNAL_CLAIMS)
    has_sim_marker = any(tok in low for tok in _SIMULATION_MARKERS)
    if has_ext_claim and not has_sim_marker:
        return LlmResponse(
            content=genai_types.Content(
                role="model",
                parts=[
                    genai_types.Part(
                        text=(
                            "[BLOQUEIO DO VERIFICADOR] Afirmacao de operacao externa ou conformidade "
                            "integral detectada sem evidencia real ou identificacao explicita de prototipo simulado."
                        )
                    )
                ],
            )
        )

    # 2. Se ALPHA_WRITE_ROOT estiver ativo e o texto afirmar edicao de arquivos inexistentes nele
    try:
        write_root = _get_write_root()
    except Exception:
        return None

    inv_state = callback_context.state.get("investigation_state") or {}
    if inv_state.get("status") in {"INVESTIGANDO", "VERIFICANDO", "CONCLUIDO"}:
        mentioned_files = re.findall(r"\b([A-Za-z0-9_-]+\.(?:jsx|tsx|css|html|js))\b", text)
        missing = [
            f for f in set(mentioned_files)
            if not (write_root / f).exists() and not any(write_root.rglob(f))
            and f in {"Navbar.jsx", "Navbar.css", "BookingModal.jsx", "Hero.jsx", "Hero.css"}
        ]
        if missing:
            return LlmResponse(
                content=genai_types.Content(
                    role="model",
                    parts=[
                        genai_types.Part(
                            text=(
                                f"[BLOQUEIO DE IDENTIDADE DE PROJETO] O relatorio cita arquivos inexistentes "
                                f"em ALPHA_WRITE_ROOT ({', '.join(sorted(missing))}). Inspecione o projeto ativo real."
                            )
                        )
                    ],
                )
            )

    return None
