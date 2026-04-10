"""
PII Redaction Middleware for django-agent-governance.

When enabled, automatically redacts PII from all request bodies before
they reach your views. Opt-out on a per-view basis using:

    @csrf_exempt
    @sensitive_post_parameters()  # Django's own redaction
    def my_view(request):
        request._skip_pii_redaction = True
        ...

Add to settings.py::

    MIDDLEWARE = [
        ...
        "agent_governance.middleware.PIIRedactionMiddleware",
    ]
"""
from __future__ import annotations

import logging
from typing import Callable

from django.http import HttpRequest, HttpResponse

logger = logging.getLogger(__name__)


class PIIRedactionMiddleware:
    """
    Django middleware that intercepts request bodies and removes PII.

    Attaches to ``request.redaction_result`` so views can inspect what was redacted.
    """

    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        self._process_request(request)
        return self.get_response(request)

    def _process_request(self, request: HttpRequest) -> None:  # noqa: PLR0912
        """Redact PII from the request body if applicable."""
        # Skip safe methods — GET, HEAD, OPTIONS don't have bodies
        if request.method in {"GET", "HEAD", "OPTIONS", "TRACE"}:
            return

        # Allow opt-out on a per-view or per-request basis
        if getattr(request, "_skip_pii_redaction", False):
            return

        # Only redact text-like content types
        content_type = request.content_type or ""
        if not any(
            ct in content_type
            for ct in ("application/json", "text/", "application/x-www-form-urlencoded")
        ):
            return

        try:
            from agent_governance.redactor import get_default_redactor

            raw_body = request.body.decode("utf-8", errors="replace")
            if not raw_body.strip():
                return

            redactor = get_default_redactor()
            result = redactor.redact(raw_body)
            request.redaction_result = result  # type: ignore[attr-defined]

            if result.was_modified:
                request._redacted_body = result.redacted  # type: ignore[attr-defined]
                logger.info(
                    "PIIRedactionMiddleware: redacted %s from %s %s",
                    result.entities_found,
                    request.method,
                    request.path,
                )
        except Exception:
            logger.exception("PIIRedactionMiddleware: unexpected error during redaction")
