"""
Settings management for django-agent-governance.

All settings are namespaced under AGENT_GOVERNANCE in your Django settings.py:

    AGENT_GOVERNANCE = {
        "LLM_BACKEND": "ollama",           # "ollama" | "openai" | "anthropic" | "gemini"
        "OLLAMA_BASE_URL": "http://localhost:11434",
        "OLLAMA_MODEL": "llama3.2:1b",
        "OPENAI_API_KEY": "",              # or set env var OPENAI_API_KEY
        "OPENAI_MODEL": "gpt-4o-mini",
        "ANTHROPIC_API_KEY": "",
        "ANTHROPIC_MODEL": "claude-3-haiku-20240307",
        "GEMINI_API_KEY": "",
        "GEMINI_MODEL": "gemini-1.5-flash",
        "PII_ENGINE": "regex",             # "regex" | "presidio"
        "PII_ENTITIES": None,              # None = all; or ["EMAIL_ADDRESS", "PHONE_NUMBER"]
        "TOKEN_BUDGET_ENABLED": False,
        "AUDIT_LOG_RETENTION_DAYS": 90,
    }
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Optional

from django.conf import settings


@dataclass
class GovernanceSettings:
    """Typed accessor for AGENT_GOVERNANCE settings with sensible defaults."""

    LLM_BACKEND: str = "ollama"
    OLLAMA_BASE_URL: str = "http://localhost:11434"
    OLLAMA_MODEL: str = "llama3.2:1b"
    OPENAI_API_KEY: str = ""
    OPENAI_MODEL: str = "gpt-4o-mini"
    ANTHROPIC_API_KEY: str = ""
    ANTHROPIC_MODEL: str = "claude-3-haiku-20240307"
    GEMINI_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-1.5-flash"
    PII_ENGINE: str = "regex"
    PII_ENTITIES: Optional[list[str]] = field(default=None)
    TOKEN_BUDGET_ENABLED: bool = False
    AUDIT_LOG_RETENTION_DAYS: int = 90

    def __post_init__(self) -> None:
        user_settings: dict[str, object] = getattr(settings, "AGENT_GOVERNANCE", {})

        for key, value in user_settings.items():
            if hasattr(self, key):
                setattr(self, key, value)

        # Allow env-var overrides for secrets (12-factor)
        if not self.OPENAI_API_KEY:
            self.OPENAI_API_KEY = os.environ.get("OPENAI_API_KEY", "")
        if not self.ANTHROPIC_API_KEY:
            self.ANTHROPIC_API_KEY = os.environ.get("ANTHROPIC_API_KEY", "")
        if not self.GEMINI_API_KEY:
            self.GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "")


governance_settings = GovernanceSettings()
