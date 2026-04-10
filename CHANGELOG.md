# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added
- `RegexRedactor` — lightweight, zero-dependency PII redaction engine
- `PresidioRedactor` — NLP-powered redaction via Microsoft Presidio (`[presidio]` extra)
- `@redact_pii` decorator — strips PII from Django views or plain string functions
- `@audit_llm_call` decorator — logs every LLM call to `LLMCallLog`
- `LLMProxy` — unified interface for Ollama (default), OpenAI, Anthropic, Gemini
- `PIIRedactionMiddleware` — auto-redacts all incoming request bodies
- `AgentAdmin` — Django Admin dashboard with cost estimates, PII hit rates, latency
- `LLMCallLog` model — immutable append-only audit record
- `RedactionEvent` model — tracks PII entity types found and redacted
- `TokenBudget` model — per-user/per-app monthly token limits
- `GovernanceSettings` — typed, namespaced Django settings with env-var override
- System checks — validates `AGENT_GOVERNANCE` config on Django startup
- Initial migration `0001_initial`
- CI matrix: Python 3.10/3.11/3.12 × Django 4.2/5.0/5.1
- PyPI trusted publisher workflow via OIDC
- Pre-commit config: ruff, black, mypy, commitizen
