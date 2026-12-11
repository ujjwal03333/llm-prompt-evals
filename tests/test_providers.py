import json

import httpx
import pytest

from prompt_evals.providers import OpenAICompatibleProvider, ProviderError


def make_provider(handler) -> OpenAICompatibleProvider:
    client = httpx.Client(transport=httpx.MockTransport(handler))
    return OpenAICompatibleProvider(
        "test-model", api_key="k", base_url="http://llm.test/v1/", client=client
    )


def test_sends_openai_style_request_and_returns_text() -> None:
    seen: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["auth"] = request.headers["authorization"]
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, json={"choices": [{"message": {"content": "Paris"}}]})

    assert make_provider(handler).complete("capital of France?") == "Paris"
    assert seen["url"] == "http://llm.test/v1/chat/completions"
    assert seen["auth"] == "Bearer k"
    assert seen["body"]["model"] == "test-model"
    assert seen["body"]["messages"] == [{"role": "user", "content": "capital of France?"}]


def test_http_error_becomes_provider_error() -> None:
    provider = make_provider(lambda request: httpx.Response(401, json={"error": "bad key"}))
    with pytest.raises(ProviderError, match="request failed"):
        provider.complete("hi")


def test_unexpected_shape_becomes_provider_error() -> None:
    provider = make_provider(lambda request: httpx.Response(200, json={"oops": True}))
    with pytest.raises(ProviderError, match="unexpected response shape"):
        provider.complete("hi")
