import re
from datetime import UTC, datetime, timedelta
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import delete, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.assistant.evidence import build_assistant_evidence_context
from app.assistant.memory import (
    archive_owner_memory,
    build_cross_session_memory_context,
    extract_explicit_memory,
    list_owner_memories,
    save_owner_memory,
)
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
from app.core.config import settings
from app.db.session import get_db

router = APIRouter(prefix="/api/v1/assistant", tags=["Assistant"])
provider = OpenAICompatibleProvider()
CONVERSATION_RETENTION_DAYS = 180
MODEL_CONTEXT_MESSAGES = 18
EVIDENCE_TERMS = {
    "breakout",
    "calendar",
    "central bank",
    "chart",
    "cpi",
    "economic",
    "forex",
    "fx",
    "gold",
    "market",
    "news",
    "price",
    "quote",
    "range",
    "rate",
    "retest",
    "risk",
    "setup",
    "signal",
    "strategy",
    "trade",
    "trading",
    "trend",
}


def _requires_evidence(user_text: str) -> bool:
    if re.search(r"\b[A-Z]{3}/?[A-Z]{3}\b", user_text.upper()):
        return True
    lowered = user_text.casefold()
    return any(term in lowered for term in EVIDENCE_TERMS)



def _purge_expired_conversations(
    session: Session,
    owner_user_id: str,
    now: datetime,
) -> None:
    expired = session.scalars(
        select(AssistantConversation).where(
            AssistantConversation.owner_user_id == owner_user_id,
            AssistantConversation.expires_at <= now,
        )
    ).all()
    for conversation in expired:
        session.execute(
            delete(AssistantMessageRecord).where(
                AssistantMessageRecord.conversation_id == conversation.id
            )
        )
        session.delete(conversation)
    if expired:
        session.commit()


@router.get("/status")
def assistant_status(
    user: AuthenticatedUser = Depends(require_argentai_owner),
):
    """Expose readiness without revealing provider credentials or configuration."""
    del user
    chat_configured = bool(
        settings.assistant_api_key.strip()
        and settings.assistant_api_base_url.strip()
        and settings.assistant_model.strip()
    )
    voice_configured = bool(
        settings.assistant_api_key.strip()
        and settings.assistant_api_base_url.strip()
        and settings.assistant_transcription_model.strip()
    )
    return {
        "status": "ready" if chat_configured else "provider_not_configured",
        "assistant": "Argentai",
        "chat": {
            "configured": chat_configured,
            "provider": "openai_compatible",
        },
        "voice_transcription": {
            "configured": voice_configured,
            "audio_limit_mb": 15,
            "audio_persisted": False,
            "transcript_persisted": False,
        },
        "conversation_memory": {
            "enabled": True,
            "owner_scoped": True,
            "retention_days": CONVERSATION_RETENTION_DAYS,
            "cross_session_retrieval": True,
            "owner_memory_journal": True,
        },
        "news": {"available": True, "delivery": "stored_headlines_only"},
        "charts": {
            "available": True,
            "source": "stored_market_observations",
            "svg_image": True,
        },
        "trading": {
            "execution_enabled": False,
            "human_approval_required": True,
        },
    }


@router.get("/memories")
def get_saved_memories(
    limit: int = Query(default=30, ge=1, le=100),
    session: Session = Depends(get_db),
    user: AuthenticatedUser = Depends(require_argentai_owner),
):
    """List durable notes explicitly saved by the authenticated owner."""
    items = list_owner_memories(session, user.id, limit=limit)
    return {
        "status": "success",
        "count": len(items),
        "memories": [
            {
                "id": str(item.id),
                "type": item.memory_type,
                "title": item.title,
                "content": item.content,
                "summary": item.summary,
                "importance": item.importance,
                "verification_status": item.verification_status,
                "created_at": item.created_at.isoformat(),
                "updated_at": item.updated_at.isoformat(),
            }
            for item in items
        ],
    }


@router.delete("/memories/{memory_id}", status_code=204)
def archive_saved_memory(
    memory_id: UUID,
    session: Session = Depends(get_db),
    user: AuthenticatedUser = Depends(require_argentai_owner),
):
    """Archive one of the owner's saved memories without hard deletion."""
    if not archive_owner_memory(session, user.id, memory_id):
        raise HTTPException(status_code=404, detail="Memory was not found.")
    session.commit()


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

    try:
        _purge_expired_conversations(session, user.id, now)
        if request.conversation_id is None:
            session.execute(select(AssistantConversation.id).limit(1))
            session.execute(select(AssistantMessageRecord.id).limit(1))
            context_messages = request.messages
        else:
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
                .where(
                    AssistantMessageRecord.conversation_id == conversation.id
                )
                .order_by(AssistantMessageRecord.created_at.desc())
                .limit(MODEL_CONTEXT_MESSAGES)
            ).all()
            context_messages = [
                AssistantMessage(role=item.role, content=item.content)
                for item in reversed(stored_messages)
            ]
            context_messages.append(request.messages[-1])
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=(
                "Assistant memory storage is unavailable; "
                "apply the pending migration."
            ),
        ) from exc

    evidence_context = None
    try:
        memory_context = build_cross_session_memory_context(
            session,
            user.id,
            request.messages[-1].content,
            exclude_conversation_id=conversation.id if conversation else None,
        )
        if _requires_evidence(request.messages[-1].content):
            evidence_context = build_assistant_evidence_context(
                session,
                request.messages[-1].content,
            )
        if memory_context:
            evidence_context = "\n\n".join(
                item for item in (memory_context, evidence_context) if item
            )
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Argentai could not retrieve its saved memory or evidence.",
        ) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Argentai could not retrieve its saved memory or evidence.",
        ) from exc

    try:
        message, model = await provider.complete(
            context_messages,
            evidence_context=evidence_context,
        )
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

        memory_content = extract_explicit_memory(
            request.messages[-1].content
        )
        memory_saved = False
        if memory_content:
            memory_saved = save_owner_memory(
                session,
                user.id,
                memory_content,
                conversation_id=conversation.id,
            )
            if memory_saved:
                message = (
                    message
                    + "\n\nSaved to your private Argentai memory journal."
                )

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
    _purge_expired_conversations(session, user.id, now)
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
    now = datetime.now(UTC)
    _purge_expired_conversations(session, user.id, now)
    item = session.scalar(
        select(AssistantConversation).where(
            AssistantConversation.id == conversation_id,
            AssistantConversation.owner_user_id == user.id,
            AssistantConversation.expires_at > now,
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
