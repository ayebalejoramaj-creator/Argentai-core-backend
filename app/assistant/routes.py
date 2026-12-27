from datetime import UTC, datetime, timedelta
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.assistant.memory_models import AssistantConversation
from app.assistant.memory_models import AssistantMessage as AssistantMessageRecord
from app.assistant.provider import (
    AssistantProviderError,
    AssistantProviderUnavailable,
    OpenAICompatibleProvider,
)
from app.assistant.schemas import (
    AssistantChatRequest,
    AssistantChatResponse,
    AssistantMessage,
)
from app.auth.neon import AuthenticatedUser, require_argentai_owner
from app.db.session import get_db

router = APIRouter(prefix="/api/v1/assistant", tags=["Assistant"])
provider = OpenAICompatibleProvider()
CONVERSATION_RETENTION_DAYS = 180
MODEL_CONTEXT_MESSAGES = 18


@router.post("/chat", response_model=AssistantChatResponse)
async def chat(
    request: AssistantChatRequest,
    session: Session = Depends(get_db),
    user: AuthenticatedUser = Depends(require_argentai_owner),
) -> AssistantChatResponse:
    """Return an owner-scoped assistant response and persist its conversation."""
    now = datetime.now(UTC)
    conversation = None
    context_messages = []

    if request.conversation_id is not None:
        conversation = session.scalar(
            select(AssistantConversation).where(
                AssistantConversation.id == request.conversation_id,
                AssistantConversation.owner_user_id == user.id,
                AssistantConversation.expires_at > now,
            )
        )
        if conversation is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Conversation was not found or has expired.",
            )
        stored_messages = session.scalars(
            select(AssistantMessageRecord)
            .where(AssistantMessageRecord.conversation_id == conversation.id)
            .order_by(AssistantMessageRecord.created_at.desc())
            .limit(MODEL_CONTEXT_MESSAGES)
        ).all()
        context_messages = [
            AssistantMessage(role=item.role, content=item.content)
            for item in reversed(stored_messages)
        ]
        context_messages.append(request.messages[-1])
    else:
        context_messages = request.messages

    try:
        message, model = await provider.complete(context_messages)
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

    try:
        if conversation is None:
            first_user_message = next(
                item.content for item in request.messages if item.role == "user"
            )
            conversation = AssistantConversation(
                owner_user_id=user.id,
                title=first_user_message[:200],
                expires_at=now + timedelta(days=CONVERSATION_RETENTION_DAYS),
            )
            session.add(conversation)
            session.flush()
            messages_to_store = request.messages
        else:
            messages_to_store = [request.messages[-1]]

        for item in messages_to_store:
            session.add(
                AssistantMessageRecord(
                    conversation_id=conversation.id,
                    role=item.role,
                    content=item.content,
                )
            )
        session.add(
            AssistantMessageRecord(
                conversation_id=conversation.id,
                role="assistant",
                content=message,
            )
        )
        conversation.updated_at = now
        conversation.expires_at = now + timedelta(days=CONVERSATION_RETENTION_DAYS)
        session.commit()
    except Exception as exc:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="The assistant response could not be saved securely.",
        ) from exc

    return AssistantChatResponse(
        status="success",
        message=message,
        model=model,
        provider="openai_compatible",
        conversation_id=conversation.id,
        conversation_persisted=True,
    )


@router.get("/conversations")
def list_conversations(
    limit: int = Query(default=30, ge=1, le=100),
    session: Session = Depends(get_db),
    user: AuthenticatedUser = Depends(require_argentai_owner),
):
    now = datetime.now(UTC)
    items = session.scalars(
        select(AssistantConversation)
        .where(
            AssistantConversation.owner_user_id == user.id,
            AssistantConversation.expires_at > now,
        )
        .order_by(AssistantConversation.updated_at.desc())
        .limit(limit)
    ).all()
    return {
        "status": "success",
        "count": len(items),
        "conversations": [
            {
                "id": str(item.id),
                "title": item.title,
                "created_at": item.created_at.isoformat(),
                "updated_at": item.updated_at.isoformat(),
                "expires_at": item.expires_at.isoformat(),
            }
            for item in items
        ],
    }


@router.get("/conversations/{conversation_id}")
def get_conversation(
    conversation_id: UUID,
    session: Session = Depends(get_db),
    user: AuthenticatedUser = Depends(require_argentai_owner),
):
    item = session.scalar(
        select(AssistantConversation).where(
            AssistantConversation.id == conversation_id,
            AssistantConversation.owner_user_id == user.id,
            AssistantConversation.expires_at > datetime.now(UTC),
        )
    )
    if item is None:
        raise HTTPException(status_code=404, detail="Conversation was not found.")
    messages = session.scalars(
        select(AssistantMessageRecord)
        .where(AssistantMessageRecord.conversation_id == item.id)
        .order_by(AssistantMessageRecord.created_at.asc())
    ).all()
    return {
        "status": "success",
        "conversation": {
            "id": str(item.id),
            "title": item.title,
            "created_at": item.created_at.isoformat(),
            "expires_at": item.expires_at.isoformat(),
            "messages": [
                {
                    "role": message.role,
                    "content": message.content,
                    "created_at": message.created_at.isoformat(),
                }
                for message in messages
            ],
        },
    }


@router.delete("/conversations/{conversation_id}", status_code=204)
def delete_conversation(
    conversation_id: UUID,
    session: Session = Depends(get_db),
    user: AuthenticatedUser = Depends(require_argentai_owner),
):
    item = session.scalar(
        select(AssistantConversation).where(
            AssistantConversation.id == conversation_id,
            AssistantConversation.owner_user_id == user.id,
        )
    )
    if item is None:
        raise HTTPException(status_code=404, detail="Conversation was not found.")
    session.execute(
        delete(AssistantMessageRecord).where(
            AssistantMessageRecord.conversation_id == item.id
        )
    )
    session.delete(item)
    session.commit()
