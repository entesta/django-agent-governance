"""Initial migration for agent_governance."""
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    initial = True

    dependencies = [
        ("auth", "0012_alter_user_first_name_max_length"),
    ]

    operations = [
        migrations.CreateModel(
            name="LLMCallLog",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False)),
                ("created_at", models.DateTimeField(auto_now_add=True, db_index=True)),
                (
                    "user",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="llm_calls",
                        to="auth.user",
                    ),
                ),
                ("session_key", models.CharField(blank=True, db_index=True, max_length=255)),
                (
                    "backend",
                    models.CharField(
                        choices=[
                            ("ollama", "Ollama (Local)"),
                            ("openai", "OpenAI"),
                            ("anthropic", "Anthropic"),
                            ("gemini", "Google Gemini"),
                            ("unknown", "Unknown"),
                        ],
                        default="unknown",
                        max_length=20,
                    ),
                ),
                ("model_name", models.CharField(max_length=100)),
                ("prompt", models.TextField()),
                ("response", models.TextField(blank=True)),
                ("system_prompt", models.TextField(blank=True)),
                ("input_tokens", models.PositiveIntegerField(default=0)),
                ("output_tokens", models.PositiveIntegerField(default=0)),
                ("latency_ms", models.FloatField(default=0.0)),
                ("pii_redacted", models.BooleanField(default=False)),
                ("error", models.TextField(blank=True)),
                ("view_name", models.CharField(blank=True, max_length=255)),
                ("extra", models.JSONField(blank=True, default=dict)),
            ],
            options={"verbose_name": "LLM Call Log", "ordering": ["-created_at"]},
        ),
        migrations.CreateModel(
            name="RedactionEvent",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False)),
                (
                    "llm_call",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="redaction_events",
                        to="agent_governance.llmcalllog",
                    ),
                ),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("entity_types", models.JSONField(default=list)),
                ("engine_used", models.CharField(default="regex", max_length=20)),
                ("entity_count", models.PositiveIntegerField(default=0)),
            ],
            options={"verbose_name": "Redaction Event", "ordering": ["-created_at"]},
        ),
        migrations.CreateModel(
            name="TokenBudget",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False)),
                (
                    "scope",
                    models.CharField(
                        choices=[("user", "Per User"), ("app", "Per App / Global")],
                        default="user",
                        max_length=10,
                    ),
                ),
                (
                    "user",
                    models.OneToOneField(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="token_budget",
                        to="auth.user",
                    ),
                ),
                ("label", models.CharField(blank=True, max_length=100)),
                ("monthly_token_limit", models.PositiveIntegerField(default=100000)),
                ("tokens_used_this_month", models.PositiveIntegerField(default=0)),
                ("reset_day", models.PositiveSmallIntegerField(default=1)),
                ("last_reset_at", models.DateTimeField(blank=True, null=True)),
                ("is_active", models.BooleanField(default=True)),
            ],
            options={"verbose_name": "Token Budget"},
        ),
        migrations.AddIndex(
            model_name="llmcalllog",
            index=models.Index(fields=["backend", "created_at"], name="llmcalllog_backend_idx"),
        ),
        migrations.AddIndex(
            model_name="llmcalllog",
            index=models.Index(fields=["user", "created_at"], name="llmcalllog_user_idx"),
        ),
    ]
