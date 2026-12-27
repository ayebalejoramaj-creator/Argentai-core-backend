import pytest
from pydantic import ValidationError

from app.assistant.schemas import AssistantChatRequest


def test_chat_request_requires_user_as_last_message():
    with pytest.raises(ValidationError):
        AssistantChatRequest(
            messages=[{"role": "assistant", "content": "Hello"}]
        )


def test_chat_request_rejects_blank_message():
    with pytest.raises(ValidationError):
        AssistantChatRequest(
            messages=[{"role": "user", "content": "   "}]
        )


def test_chat_request_accepts_bounded_conversation():
    request = AssistantChatRequest(
        messages=[
            {"role": "user", "content": "  Hi Argentai  "},
        ]
    )
    assert request.messages[0].content == "Hi Argentai"
