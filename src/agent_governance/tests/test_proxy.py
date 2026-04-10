"""Tests for the LLM proxy."""
from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from agent_governance.proxy import LLMProxy, LLMProxyError, LLMResponse


@pytest.fixture
def proxy() -> LLMProxy:
    return LLMProxy()


class TestLLMProxyOllama:
    def test_successful_ollama_call(self, proxy: LLMProxy) -> None:
        mock_response = MagicMock()
        mock_response.json.return_value = {
            "message": {"content": "Hello, world!"},
            "prompt_eval_count": 10,
            "eval_count": 5,
        }
        mock_response.raise_for_status = MagicMock()

        with patch("httpx.Client") as mock_client:
            mock_client.return_value.__enter__.return_value.post.return_value = mock_response
            result = proxy.chat("Say hello", backend="ollama")

        assert result.content == "Hello, world!"
        assert result.backend == "ollama"
        assert result.input_tokens == 10
        assert result.output_tokens == 5

    def test_ollama_connection_error_raises_llmproxy_error(self, proxy: LLMProxy) -> None:
        import httpx

        with patch("httpx.Client") as mock_client:
            mock_client.return_value.__enter__.return_value.post.side_effect = (
                httpx.ConnectError("Connection refused")
            )
            with pytest.raises(LLMProxyError, match="Cannot connect"):
                proxy.chat("test", backend="ollama")

    def test_invalid_backend_raises(self, proxy: LLMProxy) -> None:
        with pytest.raises(LLMProxyError, match="Unknown LLM backend"):
            proxy.chat("test", backend="invalid_backend")


class TestLLMProxyOpenAI:
    def test_missing_api_key_raises(self, proxy: LLMProxy) -> None:
        with patch("agent_governance.conf.governance_settings") as mock_settings:
            mock_settings.LLM_BACKEND = "openai"
            mock_settings.OPENAI_API_KEY = ""
            mock_settings.OPENAI_MODEL = "gpt-4o-mini"
            with pytest.raises(LLMProxyError, match="API key not configured"):
                proxy._call_openai("test", "system", None, 0.7, 100)

    def test_missing_openai_package_raises(self, proxy: LLMProxy) -> None:
        with patch("agent_governance.conf.governance_settings") as mock_settings:
            mock_settings.OPENAI_API_KEY = "sk-test"
            mock_settings.OPENAI_MODEL = "gpt-4o-mini"
            with patch("builtins.__import__", side_effect=ImportError("No module named 'openai'")):
                with pytest.raises((LLMProxyError, ImportError)):
                    proxy._call_openai("test", "system", None, 0.7, 100)


class TestLLMResponse:
    def test_llm_response_dataclass(self) -> None:
        r = LLMResponse(
            content="hello",
            model="llama3.2:1b",
            backend="ollama",
            input_tokens=5,
            output_tokens=3,
            latency_ms=150.0,
            raw={},
        )
        assert r.content == "hello"
        assert r.input_tokens + r.output_tokens == 8
