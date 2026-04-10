"""
Models for django-agent-governance.

Tables:
    LLMCallLog       — Immutable record of every LLM prompt/response.
    RedactionEvent   — When PII was detected and redacted.
    TokenBudget      — Per-user / per-app spending limits.
"""
from __future__ import annotations

from django.contrib.auth import get_user_model
from django.db import models
from django.utils.translation import gettext_lazy as _

User = get_user_model()


class LLMCallLog(models.Model):
    """
    Immutable audit record for a single LLM call.
    Never update or delete; only insert.
    """

    class Backend(models.TextChoices):
        OLLAMA = "ollama", _("Ollama (Local)")
        OPENAI = "openai", _("OpenAI")
        ANTHROPIC = "anthropic", _("Anthropic")
        GEMINI = "gemini", _("Google Gemini")
        UNKNOWN = "unknown", _("Unknown")

    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    user = models.ForeignKey(
        User, null=True, blank=True, on_delete=models.SET_NULL, related_name="llm_calls"
    )
    session_key = models.CharField(max_length=255, blank=True, db_index=True)
    backend = models.CharField(max_length=20, choices=Backend.choices, default=Backend.UNKNOWN)
    model_name = models.CharField(max_length=100)
    prompt = models.TextField()
    response = models.TextField(blank=True)
    system_prompt = models.TextField(blank=True)
    input_tokens = models.PositiveIntegerField(default=0)
    output_tokens = models.PositiveIntegerField(default=0)
    latency_ms = models.FloatField(default=0.0)
    pii_redacted = models.BooleanField(default=False)
    error = models.TextField(blank=True)
    view_name = models.CharField(max_length=255, blank=True)
    extra = models.JSONField(default=dict, blank=True)

    class Meta:
        verbose_name = _("LLM Call Log")
        verbose_name_plural = _("LLM Call Logs")
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["backend", "created_at"]),
            models.Index(fields=["user", "created_at"]),
        ]

    def __str__(self) -> str:
        return f"[{self.backend}] {self.model_name} @ {self.created_at:%Y-%m-%d %H:%M}"

    @property
    def total_tokens(self) -> int:
        return self.input_tokens + self.output_tokens

    # Prevent accidental mutations on immutable records
    def save(self, *args: object, **kwargs: object) -> None:  # type: ignore[override]
        if self.pk is not None:
            raise ValueError(
                "LLMCallLog is an immutable audit record and cannot be updated. "
                "Create a new record instead."
            )
        super().save(*args, **kwargs)


class RedactionEvent(models.Model):
    """Records when PII was found and redacted in an LLM call."""

    llm_call = models.ForeignKey(
        LLMCallLog, on_delete=models.CASCADE, related_name="redaction_events"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    entity_types = models.JSONField(default=list, help_text="List of PII entity types found.")
    engine_used = models.CharField(max_length=20, default="regex")
    entity_count = models.PositiveIntegerField(default=0)

    class Meta:
        verbose_name = _("Redaction Event")
        verbose_name_plural = _("Redaction Events")
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"Redaction: {self.entity_types} @ {self.created_at:%Y-%m-%d %H:%M}"


class TokenBudget(models.Model):
    """Per-user or per-app token spending limits."""

    class Scope(models.TextChoices):
        USER = "user", _("Per User")
        APP = "app", _("Per App / Global")

    scope = models.CharField(max_length=10, choices=Scope.choices, default=Scope.USER)
    user = models.OneToOneField(
        User,
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="token_budget",
    )
    label = models.CharField(
        max_length=100, blank=True, help_text="For app-scoped budgets, a human-readable label."
    )
    monthly_token_limit = models.PositiveIntegerField(
        default=100_000, help_text="Max tokens (input+output) per calendar month."
    )
    tokens_used_this_month = models.PositiveIntegerField(default=0)
    reset_day = models.PositiveSmallIntegerField(
        default=1, help_text="Day of month to reset the counter (1–28)."
    )
    last_reset_at = models.DateTimeField(null=True, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        verbose_name = _("Token Budget")
        verbose_name_plural = _("Token Budgets")

    def __str__(self) -> str:
        target = self.user or self.label or "Global"
        return f"Budget({target}): {self.tokens_used_this_month}/{self.monthly_token_limit}"

    @property
    def is_exceeded(self) -> bool:
        return self.is_active and self.tokens_used_this_month >= self.monthly_token_limit

    @property
    def remaining_tokens(self) -> int:
        return max(0, self.monthly_token_limit - self.tokens_used_this_month)
