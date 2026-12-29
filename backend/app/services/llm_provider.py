import json
from abc import ABC, abstractmethod
from typing import Any, Optional

import httpx

from app.core.config import settings


class LLMProvider(ABC):
    """Provider-independent interface for structured LLM extraction."""

    name: str

    @abstractmethod
    def is_configured(self) -> bool:
        """Return True if credentials and endpoint are configured."""

    @abstractmethod
    def extract_json(
        self, system_prompt: str, user_prompt: str
    ) -> Optional[dict[str, Any]]:
        """Send a prompt and return parsed JSON, or None on failure."""


class OpenAICompatibleProvider(LLMProvider):
    """OpenAI-compatible chat completions provider using HTTPX."""

    name = "openai-compatible"

    def __init__(
        self,
        api_key: Optional[str],
        base_url: str,
        model: str,
        timeout_s: float = 20.0,
    ) -> None:
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout_s = timeout_s

    def is_configured(self) -> bool:
        return bool(self.api_key and self.base_url and self.model)

    def extract_json(
        self, system_prompt: str, user_prompt: str
    ) -> Optional[dict[str, Any]]:
        if not self.is_configured():
            return None

        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        payload = {
            "model": self.model,
            "temperature": 0.1,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        try:
            with httpx.Client(timeout=self.timeout_s) as client:
                resp = client.post(
                    f"{self.base_url}/chat/completions",
                    headers=headers,
                    json=payload,
                )
                resp.raise_for_status()
                content = resp.json()["choices"][0]["message"]["content"]
                return json.loads(content)
        except Exception:
            return None


def get_llm_provider() -> Optional[LLMProvider]:
    """Return the configured LLM provider, or None if not configured."""
    provider = OpenAICompatibleProvider(
        api_key=settings.LLM_API_KEY,
        base_url=settings.LLM_BASE_URL,
        model=settings.LLM_MODEL,
    )
    return provider if provider.is_configured() else None
