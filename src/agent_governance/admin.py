"""
Django Admin dashboard for django-agent-governance (AgentAdmin).

Provides:
  - LLMCallLogAdmin  — searchable, filterable audit table with token cost estimates
  - RedactionEventAdmin — PII hit rate analytics
  - TokenBudgetAdmin — budget oversight

Register in your project's admin.py or let auto-discovery pick it up
since agent_governance is an installed app.
"""
from __future__ import annotations

from django.contrib import admin
from django.db.models import Avg, Count, QuerySet, Sum
from django.http import HttpRequest
from django.utils.html import format_html
from django.utils.translation import gettext_lazy as _

from agent_governance.models import LLMCallLog, RedactionEvent, TokenBudget

# ---------------------------------------------------------------------------
# Cost estimation (rough USD per 1K tokens — update as prices change)
# ---------------------------------------------------------------------------
_COST_PER_1K: dict[str, dict[str, float]] = {
    "openai": {"input": 0.00015, "output": 0.0006},      # gpt-4o-mini
    "anthropic": {"input": 0.00025, "output": 0.00125},  # claude-3-haiku
    "gemini": {"input": 0.000075, "output": 0.0003},     # gemini-1.5-flash
    "ollama": {"input": 0.0, "output": 0.0},
}


def _estimate_cost(backend: str, input_tokens: int, output_tokens: int) -> float:
    rates = _COST_PER_1K.get(backend, {"input": 0.0, "output": 0.0})
    return (input_tokens / 1000 * rates["input"]) + (output_tokens / 1000 * rates["output"])


# ---------------------------------------------------------------------------
# LLMCallLog Admin
# ---------------------------------------------------------------------------


@admin.register(LLMCallLog)
class LLMCallLogAdmin(admin.ModelAdmin):  # type: ignore[type-arg]
    """
    Read-only admin for LLM call audit logs.
    Displays cost estimates, PII flags, and latency.
    """

    list_display = (
        "created_at",
        "backend_badge",
        "model_name",
        "user",
        "input_tokens",
        "output_tokens",
        "estimated_cost_display",
        "latency_display",
        "pii_flag",
        "error_flag",
    )
    list_filter = ("backend", "pii_redacted", "created_at")
    search_fields = ("user__email", "model_name", "view_name", "session_key")
    readonly_fields = [f.name for f in LLMCallLog._meta.get_fields() if hasattr(f, "name")]
    ordering = ["-created_at"]
    date_hierarchy = "created_at"
    show_full_result_count = False

    def has_add_permission(self, request: HttpRequest) -> bool:
        return False

    def has_change_permission(self, request: HttpRequest, obj: object = None) -> bool:
        return False

    def has_delete_permission(self, request: HttpRequest, obj: object = None) -> bool:
        return False

    @admin.display(description=_("Backend"))
    def backend_badge(self, obj: LLMCallLog) -> str:
        colours = {
            "openai": "#10a37f",
            "anthropic": "#d4865c",
            "gemini": "#4285F4",
            "ollama": "#7C3AED",
        }
        colour = colours.get(obj.backend, "#6b7280")
        return format_html(
            '<span style="background:{};color:#fff;padding:2px 8px;border-radius:4px;">{}</span>',
            colour,
            obj.get_backend_display(),
        )

    @admin.display(description=_("Est. Cost (USD)"))
    def estimated_cost_display(self, obj: LLMCallLog) -> str:
        cost = _estimate_cost(obj.backend, obj.input_tokens, obj.output_tokens)
        return f"${cost:.6f}"

    @admin.display(description=_("Latency"))
    def latency_display(self, obj: LLMCallLog) -> str:
        if obj.latency_ms < 1000:
            return f"{obj.latency_ms:.0f}ms"
        return f"{obj.latency_ms / 1000:.1f}s"

    @admin.display(description=_("PII"), boolean=True)
    def pii_flag(self, obj: LLMCallLog) -> bool:
        return obj.pii_redacted

    @admin.display(description=_("Error"), boolean=True)
    def error_flag(self, obj: LLMCallLog) -> bool:
        return bool(obj.error)

    def changelist_view(
        self, request: HttpRequest, extra_context: dict[str, object] | None = None
    ) -> object:
        """Inject aggregate stats into changelist view."""
        extra_context = extra_context or {}
        qs: QuerySet[LLMCallLog] = self.get_queryset(request)
        stats = qs.aggregate(
            total_calls=Count("id"),
            total_input_tokens=Sum("input_tokens"),
            total_output_tokens=Sum("output_tokens"),
            avg_latency=Avg("latency_ms"),
        )
        extra_context["governance_stats"] = stats
        return super().changelist_view(request, extra_context=extra_context)


# ---------------------------------------------------------------------------
# RedactionEvent Admin
# ---------------------------------------------------------------------------


@admin.register(RedactionEvent)
class RedactionEventAdmin(admin.ModelAdmin):  # type: ignore[type-arg]
    list_display = ("created_at", "engine_used", "entity_types", "entity_count")
    list_filter = ("engine_used", "created_at")
    readonly_fields = [f.name for f in RedactionEvent._meta.get_fields() if hasattr(f, "name")]
    ordering = ["-created_at"]

    def has_add_permission(self, request: HttpRequest) -> bool:
        return False

    def has_change_permission(self, request: HttpRequest, obj: object = None) -> bool:
        return False


# ---------------------------------------------------------------------------
# TokenBudget Admin
# ---------------------------------------------------------------------------


@admin.register(TokenBudget)
class TokenBudgetAdmin(admin.ModelAdmin):  # type: ignore[type-arg]
    list_display = (
        "scope",
        "user",
        "label",
        "tokens_used_this_month",
        "monthly_token_limit",
        "usage_bar",
        "is_active",
    )
    list_filter = ("scope", "is_active")
    search_fields = ("user__email", "label")

    @admin.display(description=_("Usage"))
    def usage_bar(self, obj: TokenBudget) -> str:
        if obj.monthly_token_limit == 0:
            return "–"
        pct = min(100, int(obj.tokens_used_this_month / obj.monthly_token_limit * 100))
        colour = "#22c55e" if pct < 80 else "#ef4444"
        return format_html(
            '<div style="width:100px;background:#e5e7eb;border-radius:4px;">'
            '<div style="width:{}%;background:{};height:12px;border-radius:4px;"></div>'
            "</div> {}%",
            pct,
            colour,
            pct,
        )
