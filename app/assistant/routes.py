from fastapi import APIRouter, Depends, HTTPException, status

from app.assistant.provider import (
    AssistantProviderError,
    AssistantProviderUnavailable,
    OpenAICompatibleProvider,
)
from app.assistant.schemas import AssistantChatRequest, AssistantChatResponse
from app.auth.neon import AuthenticatedUser, require_argentai_owner

router = APIRouter(prefix="/api/v1/assistant", tags=["Assistant"])
provider = OpenAICompatibleProvider()


@router.post("/chat", response_model=AssistantChatResponse)
async def chat(
    request: AssistantChatRequest,
    user: AuthenticatedUser = Depends(require_argentai_owner),
) -> AssistantChatResponse:
    """Return an authenticated assistant response without persisting the chat."""
    del user  # Authentication is required; persistence is deliberately not enabled.

    try:
        message, model = await provider.complete(request.messages)
    except AssistantProviderUnavailable as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc
    except AssistantProviderError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=str(exc),
        ) from exc

    return AssistantChatResponse(
        status="success",
        message=message,
        model=model,
        provider="openai_compatible",
    )
