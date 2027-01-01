import json
import logging
import time
from abc import ABC, abstractmethod
from typing import Any, Optional

import httpx

from app.core.config import settings

logger = logging.getLogger(__name__)


class LLMProvider(ABC):
    """Provider-independent interface for structured LLM extraction."""

    name: str
    model: str
    last_usage: Optional[dict[str, Any]] = None
    last_latency_ms: Optional[float] = None

    @abstractmethod
    def is_configured(self) -> bool:
        """Return True if credentials and endpoint are configured."""

    @abstractmethod
    def extract_json(
        self, system_prompt: str, user_prompt: str
    ) -> Optional[dict[str, Any]]:
        """Send a prompt and return parsed JSON, or None on failure."""


class OpenAICompatibleProvider(LLMProvider):
    """OpenAI-compatible chat completions provider (supports Groq Cloud) using HTTPX."""

    def __init__(
        self,
        api_key: Optional[str],
        base_url: str,
        model: str,
        provider_name: str = "groq",
        timeout_s: float = 20.0,
        max_retries: int = 1,
    ) -> None:
        self.name = provider_name
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout_s = timeout_s
        self.max_retries = max_retries
        self.last_usage = None
        self.last_latency_ms = None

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

        attempts = max(1, self.max_retries + 1)
        for attempt in range(attempts):
            t0 = time.perf_counter()
            try:
                with httpx.Client(timeout=self.timeout_s) as client:
                    resp = client.post(
                        f"{self.base_url}/chat/completions",
                        headers=headers,
                        json=payload,
                    )
                    resp.raise_for_status()
                    body = resp.json()
                    self.last_latency_ms = round((time.perf_counter() - t0) * 1000, 2)
                    self.last_usage = body.get("usage")
                    logger.info(
                        "LLM %s (%s) succeeded in %.1f ms, usage=%s",
                        self.name,
                        self.model,
                        self.last_latency_ms,
                        self.last_usage,
                    )
                    content = body["choices"][0]["message"]["content"]
                    return json.loads(content)
            except (httpx.TimeoutException, httpx.HTTPStatusError) as exc:
                logger.warning(
                    "LLM %s attempt %d/%d failed: %s",
                    self.name,
                    attempt + 1,
                    attempts,
                    type(exc).__name__,
                )
                if attempt + 1 >= attempts:
                    return None
            except Exception as exc:
                logger.warning("LLM %s failed: %s", self.name, type(exc).__name__)
                return None
        return None


def get_llm_provider() -> Optional[LLMProvider]:
    """Return the configured OpenAI-compatible LLM provider, or None if incomplete."""
    missing = [
        name
        for name, val in (
            ("LLM_API_KEY", settings.LLM_API_KEY),
            ("LLM_BASE_URL", settings.LLM_BASE_URL),
            ("LLM_MODEL", settings.LLM_MODEL),
        )
        if not val
    ]
    if missing:
        logger.info("LLM provider not configured; missing: %s", ", ".join(missing))
        return None
    provider = OpenAICompatibleProvider(
        api_key=settings.LLM_API_KEY,
        base_url=settings.LLM_BASE_URL,
        model=settings.LLM_MODEL,
        provider_name="openai-compatible",
        timeout_s=settings.LLM_TIMEOUT_S,
        max_retries=settings.LLM_MAX_RETRIES,
    )
    return provider if provider.is_configured() else None
