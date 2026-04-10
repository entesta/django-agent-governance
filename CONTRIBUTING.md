# Contributing to django-agent-governance

Thank you for contributing! Please read the [ecosystem-wide CONTRIBUTING guide](https://github.com/vaultagent/vaultagent-stack/blob/main/CONTRIBUTING.md) for full standards.

## Quick Dev Setup

```bash
git clone https://github.com/vaultagent/django-agent-governance.git
cd django-agent-governance

python3 -m venv .venv
source .venv/bin/activate      # Windows: .venv\Scripts\activate

pip install -e ".[dev]"        # lightweight, regex PII engine
# pip install -e ".[dev,presidio]"  # with NLP engine

python -m pytest               # run all tests
```

## Commit Style — Conventional Commits

```
feat(redactor): add UK NIN pattern
fix(proxy): handle timeout on Ollama connection
docs(readme): add Azure OpenAI example
```

## Code Standards

- `ruff check .` — linting
- `black .` — formatting  
- `mypy src --strict` — type checking
- All public functions must have docstrings
- ≥90% test coverage enforced in CI

## Pull Request Checklist

- [ ] Tests added / updated
- [ ] `pytest` passes locally
- [ ] `ruff` and `mypy` pass
- [ ] `CHANGELOG.md` updated under `[Unreleased]`
