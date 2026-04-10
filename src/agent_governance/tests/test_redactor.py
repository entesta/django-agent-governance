"""Tests for the PII redaction engine."""
from __future__ import annotations

import pytest

from agent_governance.redactor.engine import RegexRedactor, RedactionResult


@pytest.fixture
def redactor() -> RegexRedactor:
    return RegexRedactor()


class TestRegexRedactor:
    def test_redacts_email(self, redactor: RegexRedactor) -> None:
        result = redactor.redact("Contact me at john.doe@example.com please.")
        assert "john.doe@example.com" not in result.redacted
        assert "[EMAIL_ADDRESS_1]" in result.redacted
        assert "EMAIL_ADDRESS" in result.entities_found
        assert result.was_modified

    def test_redacts_us_phone(self, redactor: RegexRedactor) -> None:
        for phone in ["555-867-5309", "(555) 867-5309", "+1 555 867 5309"]:
            result = redactor.redact(f"Call me at {phone}.")
            assert phone not in result.redacted
            assert result.was_modified

    def test_redacts_credit_card(self, redactor: RegexRedactor) -> None:
        result = redactor.redact("Card number: 4111111111111111")
        assert "4111111111111111" not in result.redacted
        assert "CREDIT_CARD" in result.entities_found

    def test_redacts_ssn(self, redactor: RegexRedactor) -> None:
        result = redactor.redact("SSN: 123-45-6789")
        assert "123-45-6789" not in result.redacted
        assert "US_SSN" in result.entities_found

    def test_redacts_ip_address(self, redactor: RegexRedactor) -> None:
        result = redactor.redact("Server at 192.168.1.100.")
        assert "192.168.1.100" not in result.redacted
        assert "IP_ADDRESS" in result.entities_found

    def test_clean_text_unchanged(self, redactor: RegexRedactor) -> None:
        text = "The quick brown fox jumps over the lazy dog."
        result = redactor.redact(text)
        assert result.redacted == text
        assert not result.was_modified
        assert result.entities_found == []

    def test_entity_filter(self, redactor: RegexRedactor) -> None:
        text = "Email: a@b.com Phone: 555-123-4567"
        result = redactor.redact(text, entities=["EMAIL_ADDRESS"])
        assert "a@b.com" not in result.redacted
        assert "555-123-4567" in result.redacted  # phone NOT redacted

    def test_empty_string(self, redactor: RegexRedactor) -> None:
        result = redactor.redact("")
        assert result.redacted == ""
        assert not result.was_modified

    def test_multiple_entities_in_one_text(self, redactor: RegexRedactor) -> None:
        text = "Email: user@company.org, IP: 10.0.0.1, Card: 5500005555555559"
        result = redactor.redact(text)
        assert "user@company.org" not in result.redacted
        assert "10.0.0.1" not in result.redacted
        assert "5500005555555559" not in result.redacted
        assert len(result.entities_found) >= 3

    def test_redaction_result_dataclass(self, redactor: RegexRedactor) -> None:
        result = redactor.redact("test@test.com")
        assert isinstance(result, RedactionResult)
        assert result.original == "test@test.com"
        assert result.was_modified is True
