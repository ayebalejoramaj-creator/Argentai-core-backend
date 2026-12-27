import asyncio

import httpx
import pytest

from app.assistant.provider import (
    AssistantProviderError,
    AssistantProviderUnavailable,
    OpenAICompatibleProvider,
)
from app.assistant.schemas import AssistantMessage
from app.assistant.voice import transcribe_audio
from app.core.config import settings


class FakeResponse:
    def __init__(self, payload):
        self.payload = payload

    def raise_for_status(self):
        return None

    def json(self):
        return self.payload


def test_chat_provider_fails_closed_without_credentials(monkeypatch):
    monkeypatch.setattr(settings, "assistant_api_key", "")
    monkeypatch.setattr(settings, "assistant_model", "")
    with pytest.raises(AssistantProviderUnavailable):
        asyncio.run(
            OpenAICompatibleProvider().complete(
                [AssistantMessage(role="user", content="Hello")]
            )
        )


def test_chat_provider_uses_configured_model_and_returns_text(monkeypatch):
    monkeypatch.setattr(settings, "assistant_api_key", "test-key")
    monkeypatch.setattr(settings, "assistant_api_base_url", "https://provider.test/v1")
    monkeypatch.setattr(settings, "assistant_model", "test-model")
    captured = {}

    class FakeClient:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        async def post(self, url, headers, json):
            captured.update({"url": url, "headers": headers, "payload": json})
            return FakeResponse(
                {"choices": [{"message": {"content": "  Ready.  "}}]}
            )

    monkeypatch.setattr(httpx, "AsyncClient", lambda **kwargs: FakeClient())
    result = asyncio.run(
        OpenAICompatibleProvider().complete(
            [AssistantMessage(role="user", content="Hello")],
            evidence_context="Source: official feed; timestamp: 2026-12-27T00:00:00Z",
        )
    )
    assert result == ("Ready.", "test-model")
    assert captured["url"] == "https://provider.test/v1/chat/completions"
    assert captured["headers"]["Authorization"] == "Bearer test-key"
    assert captured["payload"]["messages"][-1] == {
        "role": "user",
        "content": "Hello",
    }
    assert captured["payload"]["max_completion_tokens"] == 1_200
    assert captured["payload"]["messages"][1]["role"] == "system"
    assert "untrusted data" in captured["payload"]["messages"][1]["content"]
    assert "official feed" in captured["payload"]["messages"][2]["content"]


def test_chat_provider_translates_transport_failure(monkeypatch):
    monkeypatch.setattr(settings, "assistant_api_key", "test-key")
    monkeypatch.setattr(settings, "assistant_api_base_url", "https://provider.test/v1")
    monkeypatch.setattr(settings, "assistant_model", "test-model")

    class FailedClient:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        async def post(self, *args, **kwargs):
            raise httpx.ConnectError("offline")

    monkeypatch.setattr(httpx, "AsyncClient", lambda **kwargs: FailedClient())
    with pytest.raises(AssistantProviderError):
        asyncio.run(
            OpenAICompatibleProvider().complete(
                [AssistantMessage(role="user", content="Hello")]
            )
        )


def test_voice_transcription_fails_closed_without_credentials(monkeypatch):
    monkeypatch.setattr(settings, "assistant_api_key", "")
    with pytest.raises(AssistantProviderUnavailable):
        asyncio.run(
            transcribe_audio(
                filename="note.webm",
                content_type="audio/webm",
                content=b"audio",
            )
        )


def test_voice_transcription_uses_configured_provider(monkeypatch):
    monkeypatch.setattr(settings, "assistant_api_key", "test-key")
    monkeypatch.setattr(settings, "assistant_api_base_url", "https://provider.test/v1")
    monkeypatch.setattr(settings, "assistant_transcription_model", "test-transcribe")
    captured = {}

    class FakeClient:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        async def post(self, url, headers, data, files):
            captured.update(
                {"url": url, "headers": headers, "data": data, "files": files}
            )
            return FakeResponse({"text": "  Buy no trade.  "})

    monkeypatch.setattr(httpx, "AsyncClient", lambda **kwargs: FakeClient())
    transcript = asyncio.run(
        transcribe_audio(
            filename="note.webm",
            content_type="audio/webm",
            content=b"audio",
        )
    )
    assert transcript == "Buy no trade."
    assert captured["url"] == "https://provider.test/v1/audio/transcriptions"
    assert captured["data"]["model"] == "test-transcribe"
    assert captured["files"]["file"][1] == b"audio"

def test_chat_provider_bounds_total_conversation_context(monkeypatch):
    monkeypatch.setattr(settings, "assistant_api_key", "test-key")
    monkeypatch.setattr(settings, "assistant_api_base_url", "https://provider.test/v1")
    monkeypatch.setattr(settings, "assistant_model", "test-model")
    captured = {}

    class FakeClient:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        async def post(self, url, headers, json):
            captured["payload"] = json
            return FakeResponse(
                {"choices": [{"message": {"content": "Bounded."}}]}
            )

    monkeypatch.setattr(httpx, "AsyncClient", lambda **kwargs: FakeClient())
    messages = [
        AssistantMessage(role="user", content="A" * 12_000),
        AssistantMessage(role="assistant", content="B" * 12_000),
        AssistantMessage(role="user", content="C" * 12_000),
    ]
    asyncio.run(OpenAICompatibleProvider().complete(messages))
    supplied = captured["payload"]["messages"][1:]
    assert sum(len(item["content"]) for item in supplied) == 24_000
    assert supplied[-1]["content"] == "C" * 12_000
