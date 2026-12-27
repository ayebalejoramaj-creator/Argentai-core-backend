from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, field_validator


class AssistantMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=12000)

    @field_validator("content")
    @classmethod
    def content_must_not_be_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Message content cannot be blank.")
        return value.strip()


class AssistantChatRequest(BaseModel):
    conversation_id: UUID | None = None
    messages: list[AssistantMessage] = Field(min_length=1, max_length=20)

    @field_validator("messages")
    @classmethod
    def conversation_must_end_with_user(cls, value: list[AssistantMessage]):
        if value[-1].role != "user":
            raise ValueError("The final conversation message must be from the user.")
        return value


class AssistantChatResponse(BaseModel):
    status: Literal["success"]
    assistant: str = "Argentai"
    message: str
    model: str
    provider: str
    conversation_id: UUID | None = None
    conversation_persisted: bool = False
    trading_action_taken: bool = False
