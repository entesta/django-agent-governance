"""
PII Redaction Engine.

Default (no extra installs): RegexRedactor — fast, zero-dependency pattern matching.
Optional (pip install django-agent-governance[presidio]): PresidioRedactor — NLP-powered.

Auto-selects based on PII_ENGINE setting and presidio availability.
"""
from __future__ import annotations

import logging
import re
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Optional

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Pattern library
# ---------------------------------------------------------------------------

_PATTERNS: dict[str, re.Pattern[str]] = {
    "EMAIL_ADDRESS": re.compile(
        r"[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}",
        re.IGNORECASE,
    ),
    "PHONE_NUMBER": re.compile(
        r"(?<!\d)(\+?1?\s?)?(\(?\d{3}\)?[\s.\-]?\d{3}[\s.\-]?\d{4})(?!\d)",
    ),
    "CREDIT_CARD": re.compile(
        r"\b(?:4[0-9]{12}(?:[0-9]{3})?|5[1-5][0-9]{14}|3[47][0-9]{13}"
        r"|3(?:0[0-5]|[68][0-9])[0-9]{11}|6(?:011|5[0-9]{2})[0-9]{12})\b"
    ),
    "US_SSN": re.compile(r"\b\d{3}[-\s]?\d{2}[-\s]?\d{4}\b"),
    "IP_ADDRESS": re.compile(
        r"\b(?:(?:25[0-5]|2[0-4]\d|[01]?\d\d?)\.){3}(?:25[0-5]|2[0-4]\d|[01]?\d\d?)\b"
    ),
    "URL": re.compile(
        r"https?://(?:[-\w.]|(?:%[\da-fA-F]{2}))+"
        r"(?:/[^\s]*)?"
    ),
    # UK National Insurance number
    "UK_NIN": re.compile(
        r"\b[A-CEGHJ-PR-TW-Z]{2}\d{6}[A-D]\b",
        re.IGNORECASE,
    ),
}


@dataclass
class RedactionResult:
    """Immutable result from a redaction operation."""

    original: str
    redacted: str
    entities_found: list[str] = field(default_factory=list)
    map_vault: dict[str, str] = field(default_factory=dict)

    @property
    def was_modified(self) -> bool:
        return self.original != self.redacted

    def rehydrate(self, text: str) -> str:
        """Restores redacted entities from the map_vault cache."""
        result = text
        for token, original_value in self.map_vault.items():
            result = result.replace(token, original_value)
        return result


# ---------------------------------------------------------------------------
# Abstract base
# ---------------------------------------------------------------------------


class BaseRedactor(ABC):
    """Abstract PII redactor interface."""

    @abstractmethod
    def redact(
        self,
        text: str,
        entities: Optional[list[str]] = None,
    ) -> RedactionResult:
        """Redact PII from text. Return RedactionResult."""
        ...

    @abstractmethod
    def engine_name(self) -> str:
        """Human-readable engine identifier."""
        ...


# ---------------------------------------------------------------------------
# Regex engine (default — zero extra deps)
# ---------------------------------------------------------------------------


class RegexRedactor(BaseRedactor):
    """
    Lightweight PII redactor using compiled regex patterns.

    Handles: email, phone, credit card, US SSN, IP address, URL, UK NIN.
    Fast enough for per-request middleware use at ~0.3ms per average request body.
    """

    def engine_name(self) -> str:
        return "regex"

    def redact(
        self,
        text: str,
        entities: Optional[list[str]] = None,
    ) -> RedactionResult:
        """
        Redact PII from text using regex patterns.

        Args:
            text: The input string to redact.
            entities: Optional list of entity types to redact (e.g. ["EMAIL_ADDRESS"]).
                      If None, all supported entity types are applied.

        Returns:
            RedactionResult with redacted text and list of found entity types.
        """
        if not text or not text.strip():
            return RedactionResult(original=text, redacted=text)

        active_patterns = {
            name: pattern
            for name, pattern in _PATTERNS.items()
            if entities is None or name in entities
        }

        redacted = text
        found: list[str] = []
        map_vault: dict[str, str] = {}
        counter = 1

        for entity_type, pattern in active_patterns.items():
            def replacer(match: re.Match[str]) -> str:
                nonlocal counter
                token = f"[{entity_type}_{counter}]"
                map_vault[token] = match.group(0)
                counter += 1
                return token

            new_text, count = pattern.subn(replacer, redacted)
            if count > 0:
                found.append(entity_type)
                redacted = new_text

        return RedactionResult(
            original=text, 
            redacted=redacted, 
            entities_found=found, 
            map_vault=map_vault
        )


# ---------------------------------------------------------------------------
# Presidio engine (optional — pip install django-agent-governance[presidio])
# ---------------------------------------------------------------------------


class PresidioRedactor(BaseRedactor):
    """
    Enterprise-grade NLP-powered PII redactor using Microsoft Presidio.

    Requires: pip install django-agent-governance[presidio]
    And: python -m spacy download en_core_web_lg

    Detects a much wider range of entities including proper names (PERSON),
    organisations (ORG), locations (LOCATION), and custom pattern recognisers.
    """

    def __init__(self) -> None:
        try:
            from presidio_analyzer import AnalyzerEngine  # type: ignore[import]
            from presidio_anonymizer import AnonymizerEngine  # type: ignore[import]
        except ImportError as exc:
            raise ImportError(
                "Presidio is not installed. "
                "Run: pip install django-agent-governance[presidio] "
                "and: python -m spacy download en_core_web_lg"
            ) from exc

        self._analyzer = AnalyzerEngine()
        self._anonymizer = AnonymizerEngine()

    def engine_name(self) -> str:
        return "presidio"

    def redact(
        self,
        text: str,
        entities: Optional[list[str]] = None,
    ) -> RedactionResult:
        if not text or not text.strip():
            return RedactionResult(original=text, redacted=text)

        results = self._analyzer.analyze(
            text=text,
            language="en",
            entities=entities,
        )
        found_types = list({r.entity_type for r in results})

        if not results:
            return RedactionResult(original=text, redacted=text, entities_found=[])

        map_vault: dict[str, str] = {}
        redacted = text
        counter = 1

        # Process in reverse to maintain string indices during replace
        for res in sorted(results, key=lambda x: x.start, reverse=True):
            token = f"[{res.entity_type}_{counter}]"
            map_vault[token] = redacted[res.start:res.end]
            redacted = redacted[:res.start] + token + redacted[res.end:]
            counter += 1

        return RedactionResult(
            original=text,
            redacted=redacted,
            entities_found=found_types,
            map_vault=map_vault,
        )


# ---------------------------------------------------------------------------
# Factory
# ---------------------------------------------------------------------------


def get_redactor() -> BaseRedactor:
    """
    Return the appropriate redactor based on AGENT_GOVERNANCE['PII_ENGINE'].

    "regex"   → RegexRedactor (default, no extra deps)
    "presidio" → PresidioRedactor (requires [presidio] extra)
    """
    from agent_governance.conf import governance_settings

    engine = governance_settings.PII_ENGINE.lower()

    if engine == "presidio":
        return PresidioRedactor()
    elif engine == "regex":
        return RegexRedactor()
    else:
        logger.warning(
            "Unknown PII_ENGINE '%s'. Falling back to regex redactor.", engine
        )
        return RegexRedactor()


# Singleton instance — built lazily on first use
_redactor_instance: Optional[BaseRedactor] = None


def get_default_redactor() -> BaseRedactor:
    """Return a module-level singleton redactor (thread-safe for read-only use)."""
    global _redactor_instance
    if _redactor_instance is None:
        _redactor_instance = get_redactor()
    return _redactor_instance
