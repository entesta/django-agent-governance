"""Tests for decorators: @redact_pii and @audit_llm_call."""
from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest
from django.test import RequestFactory

from agent_governance.decorators import audit_llm_call, redact_pii


@pytest.fixture
def factory() -> RequestFactory:
    return RequestFactory()


class TestRedactPiiDecorator:
    def test_redacts_email_in_request_body(self, factory: RequestFactory) -> None:
        request = factory.post(
            "/api/chat/",
            data='{"prompt": "My email is test@example.com"}',
            content_type="application/json",
        )

        @redact_pii
        def my_view(req):  # type: ignore[no-untyped-def]
            return req

        result_req = my_view(request)
        assert hasattr(result_req, "redaction_result")
        assert result_req.redaction_result.was_modified

    def test_clean_request_not_modified(self, factory: RequestFactory) -> None:
        request = factory.post(
            "/api/chat/",
            data='{"prompt": "Tell me about Django"}',
            content_type="application/json",
        )

        @redact_pii
        def my_view(req):  # type: ignore[no-untyped-def]
            return req

        result_req = my_view(request)
        assert hasattr(result_req, "redaction_result")
        assert not result_req.redaction_result.was_modified

    def test_redacts_string_argument(self) -> None:
        @redact_pii
        def process(text: str) -> str:
            return text

        result = process("My email is hello@world.com")
        assert "hello@world.com" not in result
        assert "[EMAIL_ADDRESS_1]" in result

    def test_entity_filter_kwarg(self) -> None:
        @redact_pii(entities=["EMAIL_ADDRESS"])
        def process(text: str) -> str:
            return text

        result = process("Email: a@b.com Phone: 555-123-4567")
        assert "a@b.com" not in result
        assert "555-123-4567" in result  # Phone NOT filtered


@pytest.mark.django_db
class TestAuditLLMCallDecorator:
    def test_logs_successful_call(self) -> None:
        from agent_governance.models import LLMCallLog

        @audit_llm_call
        def my_llm_fn(prompt: str) -> str:
            return "The answer is 42."

        my_llm_fn("What is the meaning of life?")
        
        # In tests with factory/wrapping, qualname might be slightly different
        # but filter by part of it or exactly if we know it.
        assert LLMCallLog.objects.filter(view_name__icontains="my_llm_fn").exists()

    def test_logs_error_on_exception(self) -> None:
        from agent_governance.models import LLMCallLog

        @audit_llm_call
        def bad_fn(prompt: str) -> str:
            raise ValueError("LLM down")

        with pytest.raises(ValueError, match="LLM down"):
            bad_fn("test prompt")

        log = LLMCallLog.objects.filter(view_name__icontains="bad_fn").first()
        assert log is not None
        assert "LLM down" in log.error

    def test_redacted_prompt_not_stored(self) -> None:
        from agent_governance.models import LLMCallLog

        @audit_llm_call(log_prompt=False)
        def private_fn(prompt: str) -> str:
            return "ok"

        private_fn("sensitive data here")
        log = LLMCallLog.objects.filter(view_name__icontains="private_fn").first()
        assert log is not None
        assert log.prompt == "[REDACTED]"
