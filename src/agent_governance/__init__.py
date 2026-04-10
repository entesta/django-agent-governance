"""
django-agent-governance
~~~~~~~~~~~~~~~~~~~~~~~
AI governance and PII protection for Django projects.

Provides:
- @redact_pii and @audit_llm_call decorators
- LLM-agnostic proxy (Ollama default, OpenAI/Anthropic optional)
- AgentAdmin dashboard for cost and quality monitoring
- Automatic PII redaction middleware
"""

__version__ = "0.1.0"
__author__ = "VaultAgent"
__license__ = "MIT"

default_app_config = "agent_governance.apps.AgentGovernanceConfig"
