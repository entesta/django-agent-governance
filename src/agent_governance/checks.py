"""
System checks for django-agent-governance.
Validates settings on Django startup.
"""
from __future__ import annotations

from django.core.checks import Error, Warning, register

from agent_governance.conf import governance_settings


@register()
def check_llm_backend(app_configs: object, **kwargs: object) -> list[Error | Warning]:  # type: ignore[type-arg]
    errors: list[Error | Warning] = []
    valid_backends = {"ollama", "openai", "anthropic", "gemini", "mock"}
    backend = governance_settings.LLM_BACKEND

    if backend not in valid_backends:
        errors.append(
            Error(
                f"AGENT_GOVERNANCE['LLM_BACKEND'] = '{backend}' is not valid.",
                hint=f"Choose one of: {', '.join(sorted(valid_backends))}",
                id="agent_governance.E001",
            )
        )

    if backend == "openai" and not governance_settings.OPENAI_API_KEY:
        errors.append(
            Warning(
                "AGENT_GOVERNANCE['LLM_BACKEND'] is 'openai' but OPENAI_API_KEY is not set.",
                hint="Set AGENT_GOVERNANCE['OPENAI_API_KEY'] or the OPENAI_API_KEY env var.",
                id="agent_governance.W001",
            )
        )

    return errors
