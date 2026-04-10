"""
LLM-agnostic proxy for django-agent-governance.

Provides a unified interface to:
  - Ollama        (default — local, no API key)
  - OpenAI        (pip install django-agent-governance[openai])
  - Anthropic     (pip install django-agent-governance[anthropic])
  - Gemini        (pip install google-generativeai)

Usage:
    from agent_governance.proxy import LLMProxy

    proxy = LLMProxy()
    response = proxy.chat("Summarize this document: ...")
    print(response.content)

    # Or switch backend per-call:
    response = proxy.chat("...", backend="anthropic")
"""
from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from typing import Optional

import httpx

from agent_governance.conf import governance_settings

logger = logging.getLogger(__name__)


@dataclass
class LLMResponse:
    """Standardised response from any LLM backend."""

    content: str
    model: str
    backend: str
    input_tokens: int
    output_tokens: int
    latency_ms: float
    raw: dict[str, object]


class LLMProxyError(Exception):
    """Raised when the LLM backend returns an error or is unreachable."""


class TokenBudgetExceeded(Exception):
    """Raised when user/app token budget is exhausted."""


class LLMProxy:
    """
    LLM-agnostic chat proxy.

    Reads backend from AGENT_GOVERNANCE['LLM_BACKEND'] by default.
    Each call can override the backend with the `backend` parameter.
    """

    def chat(
        self,
        prompt: str,
        *,
        system: str = "You are a helpful assistant.",
        backend: Optional[str] = None,
        model: Optional[str] = None,
        temperature: float = 0.7,
        max_tokens: int = 1024,
    ) -> LLMResponse:
        """
        Send a chat message to the configured LLM backend.

        Args:
            prompt: The user message.
            system: Optional system prompt.
            backend: Override the default backend for this call.
            model: Override the default model for this call.
            temperature: Sampling temperature.
            max_tokens: Maximum output tokens.

        Returns:
            LLMResponse with content, token counts, and latency.

        Raises:
            LLMProxyError: If the backend is unreachable or returns an error.
        """
        active_backend = backend or governance_settings.LLM_BACKEND

        router = {
            "ollama": self._call_ollama,
            "openai": self._call_openai,
            "anthropic": self._call_anthropic,
            "gemini": self._call_gemini,
            "mock": self._call_mock,
        }

        if active_backend not in router:
            raise LLMProxyError(
                f"Unknown LLM backend '{active_backend}'. "
                f"Valid options: {', '.join(router.keys())}"
            )

        logger.debug("LLMProxy → backend=%s model=%s", active_backend, model)
        start = time.perf_counter()

        try:
            response = router[active_backend](
                prompt=prompt,
                system=system,
                model=model,
                temperature=temperature,
                max_tokens=max_tokens,
            )
        except httpx.ConnectError as exc:
            raise LLMProxyError(
                f"Cannot connect to '{active_backend}' backend. "
                "Is Ollama running at localhost:11434?"
            ) from exc
        except Exception as exc:
            raise LLMProxyError(f"LLM call failed: {exc}") from exc

        elapsed = (time.perf_counter() - start) * 1000
        response.latency_ms = elapsed
        logger.info(
            "LLMProxy response backend=%s tokens_in=%d tokens_out=%d latency_ms=%.1f",
            active_backend,
            response.input_tokens,
            response.output_tokens,
            elapsed,
        )
        return response

    # ------------------------------------------------------------------
    # Backend implementations
    # ------------------------------------------------------------------

    def _call_ollama(
        self,
        prompt: str,
        system: str,
        model: Optional[str],
        temperature: float,
        max_tokens: int,
    ) -> LLMResponse:
        resolved_model = model or governance_settings.OLLAMA_MODEL
        base_url = governance_settings.OLLAMA_BASE_URL

        payload = {
            "model": resolved_model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": prompt},
            ],
            "stream": False,
            "options": {"temperature": temperature, "num_predict": max_tokens},
        }

        with httpx.Client(timeout=120) as client:
            resp = client.post(f"{base_url}/api/chat", json=payload)
            resp.raise_for_status()
            data: dict[str, object] = resp.json()

        message = data.get("message", {})  # type: ignore[assignment]
        content = message.get("content", "") if isinstance(message, dict) else ""  # type: ignore[attr-defined]
        usage = data.get("usage", {}) or {}  # type: ignore[assignment]

        return LLMResponse(
            content=str(content),
            model=resolved_model,
            backend="ollama",
            input_tokens=int(data.get("prompt_eval_count", 0)),  # type: ignore[arg-type]
            output_tokens=int(data.get("eval_count", 0)),  # type: ignore[arg-type]
            latency_ms=0.0,
            raw=data,
        )

    def _call_openai(
        self,
        prompt: str,
        system: str,
        model: Optional[str],
        temperature: float,
        max_tokens: int,
    ) -> LLMResponse:
        try:
            import openai  # type: ignore[import]
        except ImportError as exc:
            raise LLMProxyError(
                "OpenAI SDK not installed. Run: pip install django-agent-governance[openai]"
            ) from exc

        resolved_model = model or governance_settings.OPENAI_MODEL
        api_key = governance_settings.OPENAI_API_KEY

        if not api_key:
            raise LLMProxyError(
                "OpenAI API key not configured. "
                "Set AGENT_GOVERNANCE['OPENAI_API_KEY'] or the OPENAI_API_KEY env var."
            )

        client = openai.OpenAI(api_key=api_key)
        resp = client.chat.completions.create(
            model=resolved_model,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": prompt},
            ],
            temperature=temperature,
            max_tokens=max_tokens,
        )

        choice = resp.choices[0]
        usage = resp.usage

        return LLMResponse(
            content=choice.message.content or "",
            model=resolved_model,
            backend="openai",
            input_tokens=usage.prompt_tokens if usage else 0,
            output_tokens=usage.completion_tokens if usage else 0,
            latency_ms=0.0,
            raw=resp.model_dump(),
        )

    def _call_anthropic(
        self,
        prompt: str,
        system: str,
        model: Optional[str],
        temperature: float,
        max_tokens: int,
    ) -> LLMResponse:
        try:
            import anthropic  # type: ignore[import]
        except ImportError as exc:
            raise LLMProxyError(
                "Anthropic SDK not installed. Run: pip install django-agent-governance[anthropic]"
            ) from exc

        resolved_model = model or governance_settings.ANTHROPIC_MODEL
        api_key = governance_settings.ANTHROPIC_API_KEY

        if not api_key:
            raise LLMProxyError(
                "Anthropic API key not configured. "
                "Set AGENT_GOVERNANCE['ANTHROPIC_API_KEY'] or the ANTHROPIC_API_KEY env var."
            )

        client = anthropic.Anthropic(api_key=api_key)
        resp = client.messages.create(
            model=resolved_model,
            max_tokens=max_tokens,
            system=system,
            messages=[{"role": "user", "content": prompt}],
            temperature=temperature,
        )

        return LLMResponse(
            content=resp.content[0].text if resp.content else "",
            model=resolved_model,
            backend="anthropic",
            input_tokens=resp.usage.input_tokens,
            output_tokens=resp.usage.output_tokens,
            latency_ms=0.0,
            raw={"id": resp.id, "model": resp.model},
        )

    def _call_gemini(
        self,
        prompt: str,
        system: str,
        model: Optional[str],
        temperature: float,
        max_tokens: int,
    ) -> LLMResponse:
        try:
            import google.generativeai as genai  # type: ignore[import]
        except ImportError as exc:
            raise LLMProxyError(
                "Google GenerativeAI SDK not installed. "
                "Run: pip install google-generativeai"
            ) from exc

        resolved_model = model or governance_settings.GEMINI_MODEL
        api_key = governance_settings.GEMINI_API_KEY

        if not api_key:
            raise LLMProxyError(
                "Gemini API key not configured. "
                "Set AGENT_GOVERNANCE['GEMINI_API_KEY'] or the GEMINI_API_KEY env var."
            )

        genai.configure(api_key=api_key)
        gmodel = genai.GenerativeModel(
            model_name=resolved_model,
            system_instruction=system,
            generation_config=genai.types.GenerationConfig(
                temperature=temperature,
                max_output_tokens=max_tokens,
            ),
        )
        resp = gmodel.generate_content(prompt)

        usage = resp.usage_metadata
        return LLMResponse(
            content=resp.text,
            model=resolved_model,
            backend="gemini",
            input_tokens=usage.prompt_token_count if usage else 0,
            output_tokens=usage.candidates_token_count if usage else 0,
            latency_ms=0.0,
            raw={"model": resolved_model},
        )

    def _call_mock(
        self,
        prompt: str,
        system: str,
        model: Optional[str],
        temperature: float,
        max_tokens: int,
    ) -> LLMResponse:
        return LLMResponse(
            content=f"I have processed your request. (Mock Response)",
            model="mock-v1",
            backend="mock",
            input_tokens=len(prompt) // 4,
            output_tokens=20,
            latency_ms=50.0,
            raw={},
        )
