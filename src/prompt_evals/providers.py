"""Model providers: an offline fake and any OpenAI-compatible chat endpoint."""

from __future__ import annotations

import os
from collections.abc import Mapping
from typing import Protocol

import httpx


class ProviderError(RuntimeError):
    """A model call failed (network, HTTP status or unexpected response shape)."""


class Provider(Protocol):
    def complete(self, prompt: str) -> str:
        """Send one user prompt and return the model's text reply."""
        ...


class FakeProvider:
    """Offline provider that returns canned text keyed by the exact prompt."""

    def __init__(self, responses: Mapping[str, str]) -> None:
        self._responses = dict(responses)

    def complete(self, prompt: str) -> str:
        try:
            return self._responses[prompt]
        except KeyError:
            raise ProviderError(
                "no canned reply for this prompt; add 'fake_output' to the case"
            ) from None


class OpenAICompatibleProvider:
    """Calls POST {base_url}/chat/completions, e.g. OpenAI, Ollama, vLLM or LiteLLM."""

    def __init__(
        self,
        model: str,
        api_key: str | None = None,
        base_url: str | None = None,
        client: httpx.Client | None = None,
    ) -> None:
        self.model = model
        self._api_key = api_key if api_key is not None else os.environ.get("OPENAI_API_KEY", "")
        self._base_url = (
            base_url or os.environ.get("OPENAI_BASE_URL") or "https://api.openai.com/v1"
        ).rstrip("/")
        self._client = client or httpx.Client(timeout=60)

    def complete(self, prompt: str) -> str:
        headers = {"Authorization": f"Bearer {self._api_key}"} if self._api_key else {}
        body = {
            "model": self.model,
            "temperature": 0,
            "messages": [{"role": "user", "content": prompt}],
        }
        try:
            response = self._client.post(
                f"{self._base_url}/chat/completions", json=body, headers=headers
            )
            response.raise_for_status()
            return str(response.json()["choices"][0]["message"]["content"] or "")
        except httpx.HTTPError as exc:
            raise ProviderError(f"request failed: {exc}") from exc
        except (KeyError, IndexError, TypeError, ValueError) as exc:
            raise ProviderError(f"unexpected response shape: {exc!r}") from exc
