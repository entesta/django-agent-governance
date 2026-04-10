"""Pytest configuration for django-agent-governance tests."""
import os


def pytest_configure(config):  # type: ignore[no-untyped-def]
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "tests.settings")
