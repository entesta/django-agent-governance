"""
Decorators for django-agent-governance.

@redact_pii     — Strips PII from request body or string arguments before processing.
@audit_llm_call — Wraps functions that call LLMs; logs prompt, response, tokens, latency.

Examples::

    from agent_governance.decorators import redact_pii, audit_llm_call

    @redact_pii
    def my_view(request):
        # request.body is now PII-free
        ...

    @audit_llm_call
    def generate_summary(prompt: str) -> str:
        return proxy.chat(prompt).content
"""
from __future__ import annotations

import functools
import logging
import time
import json
from typing import Any, Callable, Optional, TypeVar, cast

from django.http import HttpRequest

logger = logging.getLogger(__name__)

F = TypeVar("F", bound=Callable[..., Any])


def redact_pii(
    func: Optional[F] = None,
    *,
    entities: Optional[list[str]] = None,
    redact_response: bool = False,
) -> Any:
    """
    Decorator that redacts PII from the request body before calling the wrapped view.

    When applied to a Django view, it replaces ``request.body`` with a PII-free
    version and attaches ``request.redaction_result`` for downstream inspection.

    Can also be used on any function accepting a string as its first argument::

        @redact_pii(entities=["EMAIL_ADDRESS", "PHONE_NUMBER"])
        def process_text(text: str) -> str:
            ...

    Args:
        entities: Optional list of PII entity types to redact.
                  Defaults to all supported entity types.
        redact_response: If True, also redacts the return value (for string returns).
    """

    def decorator(fn: F) -> F:
        @functools.wraps(fn)
        def wrapper(*args: Any, **kwargs: Any) -> Any:
            from agent_governance.redactor import get_default_redactor
            from agent_governance.redactor.engine import RedactionResult

            redactor = get_default_redactor()
            master_result = RedactionResult(original="", redacted="", entities_found=[], map_vault={})

            def _clean_data(data: Any) -> Any:
                if isinstance(data, str):
                    res = redactor.redact(data, entities=entities)
                    master_result.entities_found.extend(res.entities_found)
                    master_result.map_vault.update(res.map_vault)
                    return res.redacted
                elif isinstance(data, dict):
                    return {k: _clean_data(v) for k, v in data.items()}
                elif isinstance(data, list):
                    return [_clean_data(item) for item in data]
                return data

            # Check if first arg is an HttpRequest (Django view)
            if args and isinstance(args[0], HttpRequest):
                request = args[0]
                
                content_type = request.content_type if hasattr(request, "content_type") else request.META.get("CONTENT_TYPE", "")
                raw_body = request.body.decode("utf-8", errors="replace")
                master_result.original = raw_body

                if "application/json" in content_type:
                    try:
                        json_data = json.loads(raw_body)
                        sanitized_json = _clean_data(json_data)
                        request.sanitized_data = sanitized_json
                        
                        # Monkey-patch raw body for legacy middleware compatibility
                        redacted_body_str = json.dumps(sanitized_json)
                        request._redacted_body = redacted_body_str.encode("utf-8")
                        master_result.redacted = redacted_body_str
                    except json.JSONDecodeError:
                        res = redactor.redact(raw_body, entities=entities)
                        request.sanitized_data = res.redacted
                        request._redacted_body = res.redacted.encode("utf-8")
                        master_result.redacted = res.redacted
                        master_result.entities_found.extend(res.entities_found)
                        master_result.map_vault.update(res.map_vault)
                else:
                    # Form URL Encoded or similar - clean POST dict
                    sanitized_post = _clean_data(dict(request.POST))
                    request.sanitized_data = sanitized_post
                    
                    # Also fallback on raw text
                    res = redactor.redact(raw_body, entities=entities)
                    request._redacted_body = res.redacted.encode("utf-8")
                    master_result.redacted = res.redacted
                    master_result.entities_found.extend(res.entities_found)
                    master_result.map_vault.update(res.map_vault)

                request.redaction_result = master_result

                if master_result.entities_found:
                    logger.info(
                        "redact_pii: PII removed from request. entities=%s view=%s",
                        list(set(master_result.entities_found)),
                        fn.__qualname__,
                    )

            # Or if first arg is a plain string
            elif args and isinstance(args[0], str):
                master_result = redactor.redact(args[0], entities=entities)
                args = (master_result.redacted, *args[1:])

            response = fn(*args, **kwargs)

            if redact_response and isinstance(response, str):
                response = redactor.redact(response, entities=entities).redacted

            return response

        return cast(F, wrapper)

    # Support both @redact_pii and @redact_pii(entities=[...])
    if func is not None:
        return decorator(func)
    return decorator


def audit_llm_call(
    func: Optional[F] = None,
    *,
    log_prompt: bool = True,
    log_response: bool = True,
) -> Any:
    """
    Decorator that records every LLM call to ``LLMCallLog``.

    Apply to any function that:
    - Accepts a ``prompt`` string (as first arg or keyword arg)
    - Returns a string or an ``LLMResponse``-compatible object

    Example::

        @audit_llm_call
        def answer_question(prompt: str) -> str:
            return proxy.chat(prompt).content

    Args:
        log_prompt: If False, stores '[REDACTED]' instead of the actual prompt.
        log_response: If False, stores '[REDACTED]' instead of the actual response.
    """

    def decorator(fn: F) -> F:
        @functools.wraps(fn)
        def wrapper(*args: Any, **kwargs: Any) -> Any:
            from agent_governance.models import LLMCallLog

            start = time.perf_counter()
            error_msg = ""
            result = None

            # Extract prompt
            prompt: str = ""
            if args and isinstance(args[0], str):
                prompt = args[0]
            elif "prompt" in kwargs:
                prompt = str(kwargs["prompt"])

            try:
                result = fn(*args, **kwargs)
                return result
            except Exception as exc:
                error_msg = str(exc)
                raise
            finally:
                elapsed_ms = (time.perf_counter() - start) * 1000

                # Determine content / token counts from result
                content = ""
                input_tokens = 0
                output_tokens = 0
                backend = "unknown"
                model_name = ""

                if result is not None:
                    if isinstance(result, str):
                        content = result
                    elif hasattr(result, "content"):
                        content = getattr(result, "content", "")
                        input_tokens = getattr(result, "input_tokens", 0)
                        output_tokens = getattr(result, "output_tokens", 0)
                        backend = getattr(result, "backend", "unknown")
                        model_name = getattr(result, "model", "")

                try:
                    LLMCallLog.objects.create(
                        prompt=prompt if log_prompt else "[REDACTED]",
                        response=content if log_response else "[REDACTED]",
                        backend=backend,
                        model_name=model_name,
                        input_tokens=input_tokens,
                        output_tokens=output_tokens,
                        latency_ms=elapsed_ms,
                        error=error_msg,
                        view_name=fn.__qualname__,
                    )
                except Exception:
                    logger.exception("audit_llm_call: failed to write LLMCallLog")

        return cast(F, wrapper)

    if func is not None:
        return decorator(func)
    return decorator
