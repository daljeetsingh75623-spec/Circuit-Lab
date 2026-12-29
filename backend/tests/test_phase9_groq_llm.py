from unittest.mock import MagicMock, patch

import httpx
from fastapi.testclient import TestClient

from app.core.config import settings
from app.main import app
from app.services.llm_provider import OpenAICompatibleProvider, get_llm_provider


def test_groq_default_configuration() -> None:
    assert settings.LLM_PROVIDER == "groq"
    assert settings.LLM_MODEL == "openai/gpt-oss-120b"
    assert settings.LLM_BASE_URL == "https://api.groq.com/openai/v1"


def test_missing_api_key_returns_none() -> None:
    with patch("app.services.llm_provider.settings.GROQ_API_KEY", None):
        with patch("app.services.llm_provider.settings.LLM_API_KEY", None):
            assert get_llm_provider() is None


def test_groq_provider_valid_response_usage_and_latency() -> None:
    provider = OpenAICompatibleProvider(
        api_key="gsk_test_key",
        base_url="https://api.groq.com/openai/v1",
        model="openai/gpt-oss-120b",
        provider_name="groq",
        max_retries=1,
    )
    mock_resp = MagicMock()
    mock_resp.json.return_value = {
        "choices": [{"message": {"content": '{"circuit_type": "Differential CTLE"}'}}],
        "usage": {"prompt_tokens": 50, "completion_tokens": 12, "total_tokens": 62},
    }
    mock_resp.raise_for_status.return_value = None

    with patch("httpx.Client.post", return_value=mock_resp):
        res = provider.extract_json("sys", "user")
        assert res == {"circuit_type": "Differential CTLE"}
        assert provider.last_usage == {
            "prompt_tokens": 50,
            "completion_tokens": 12,
            "total_tokens": 62,
        }
        assert provider.last_latency_ms is not None


def test_groq_provider_invalid_key_timeout_and_bad_json() -> None:
    provider = OpenAICompatibleProvider(
        api_key="gsk_invalid",
        base_url="https://api.groq.com/openai/v1",
        model="openai/gpt-oss-120b",
        provider_name="groq",
        max_retries=1,
    )

    # 401 Unauthorized
    req = httpx.Request("POST", "https://api.groq.com/openai/v1/chat/completions")
    resp_401 = httpx.Response(401, request=req)
    with patch("httpx.Client.post", side_effect=httpx.HTTPStatusError("401", request=req, response=resp_401)):
        assert provider.extract_json("sys", "user") is None

    # Timeout
    with patch("httpx.Client.post", side_effect=httpx.TimeoutException("timeout")):
        assert provider.extract_json("sys", "user") is None

    # Invalid JSON
    bad_json = MagicMock()
    bad_json.json.return_value = {"choices": [{"message": {"content": "not-json"}}]}
    bad_json.raise_for_status.return_value = None
    with patch("httpx.Client.post", return_value=bad_json):
        assert provider.extract_json("sys", "user") is None


def test_health_exposes_llm_metadata_without_secrets() -> None:
    with TestClient(app) as client:
        r = client.get("/api/health")
        assert r.status_code == 200
        data = r.json()
        assert data["llm_provider"] == "groq"
        assert data["llm_model"] == "openai/gpt-oss-120b"
        assert "api_key" not in str(data).lower()
