from django.apps import AppConfig


class AgentGovernanceConfig(AppConfig):
    """Django AppConfig for django-agent-governance."""

    name = "agent_governance"
    verbose_name = "Agent Governance"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self) -> None:
        """Validate settings and perform startup checks."""
        from agent_governance import checks  # noqa: F401 — registers system checks
