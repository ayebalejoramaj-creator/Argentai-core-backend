"""Cross-session memory retrieval and explicit owner memory capture.

Argentai keeps its conversation history and trade journal in PostgreSQL. This
module retrieves relevant prior records for the authenticated owner and lets
the owner explicitly save durable notes without making another model call.
"""
import re
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.assistant.memory_models import (
    AssistantConversation,
    AssistantMessage,
)
from app.journal.models import Trade, TradeDecision
from app.memory.models import MemoryRecord

_STOPWORDS = {
    "about", "after", "again", "also", "analysis", "analyze", "argentai",
    "could", "from", "have", "into", "just", "market", "markets", "please",
    "should", "that", "their", "there", "these", "those", "this", "today",
    "trade", "trading", "what", "when", "where", "which", "would", "with",
}
_MAX_TERMS = 6
_MAX_MEMORY_ITEMS = 4
_MAX_HISTORY_ITEMS = 4
_MAX_JOURNAL_ITEMS = 3
_MAX_CONTEXT_CHARACTERS = 3_000


def _terms(value: str) -> list[str]:
    candidates = re.findall(r"[A-Za-z0-9]{3,}", value.casefold())
    return list(dict.fromkeys(
        term for term in candidates if term not in _STOPWORDS
    ))[:_MAX_TERMS]


def _matches(terms: list[str], *columns):
    clauses = [
        column.ilike(f"%{term}%")
        for column in columns
        for term in terms
    ]
    return or_(*clauses)


def extract_explicit_memory(user_text: str) -> str | None:
    """Return content only when the owner clearly asks Argentai to retain it."""
    patterns = (
        r"^\s*(?:please\s+)?remember\s+this\s*[:,-]\s*(.+?)\s*$",
        r"^\s*(?:please\s+)?remember(?:\s+that)?\s+(?!(?:this|it)\b)(.+?)\s*$",
        r"^\s*(?:please\s+)?save\s+(?:this|that)(?:\s+to\s+(?:my\s+)?memory)?\s*[:,-]\s*(.+?)\s*$",
        r"^\s*(?:please\s+)?(?:journal|log|record)\s+this\s*[:,-]\s*(.+?)\s*$",
    )
    for pattern in patterns:
        match = re.match(pattern, user_text, flags=re.IGNORECASE | re.DOTALL)
        if match:
            content = match.group(1).strip()
            if content:
                return content[:8_000]
    return None


def save_owner_memory(
    session: Session,
    owner_user_id: str,
    content: str,
    conversation_id: UUID | None = None,
) -> bool:
    """Save an explicitly requested, owner-scoped memory without duplicates."""
    normalized = " ".join(content.split())
    if not normalized:
        return False

    owner_filter = (
        MemoryRecord.memory_metadata["owner_user_id"].as_string()
        == owner_user_id
    )
    duplicate = session.scalar(
        select(MemoryRecord.id).where(
            owner_filter,
            MemoryRecord.is_active.is_(True),
            MemoryRecord.content == normalized,
        ).limit(1)
    )
    if duplicate is not None:
        return False

    title = normalized[:197].rstrip()
    if len(normalized) > 197:
        title = f"{title}..."
    metadata = {
        "owner_user_id": owner_user_id,
        "capture_method": "explicit_chat_request",
    }
    if conversation_id is not None:
        metadata["conversation_id"] = str(conversation_id)

    session.add(
        MemoryRecord(
            memory_type="OWNER_NOTE",
            title=title,
            content=normalized,
            summary=normalized[:1_000],
            source_type="assistant_chat",
            source_reference=str(conversation_id) if conversation_id else None,
            verification_status="UNVERIFIED",
            importance=8,
            memory_metadata=metadata,
            is_active=True,
            expires_at=None,
        )
    )
    return True


def list_owner_memories(
    session: Session,
    owner_user_id: str,
    limit: int = 30,
) -> list[MemoryRecord]:
    """List only active memory entries belonging to the authenticated owner."""
    owner_filter = (
        MemoryRecord.memory_metadata["owner_user_id"].as_string()
        == owner_user_id
    )
    now = datetime.now(UTC)
    return session.scalars(
        select(MemoryRecord)
        .where(
            owner_filter,
            MemoryRecord.is_active.is_(True),
            or_(
                MemoryRecord.expires_at.is_(None),
                MemoryRecord.expires_at > now,
            ),
        )
        .order_by(
            MemoryRecord.importance.desc(),
            MemoryRecord.updated_at.desc(),
        )
        .limit(limit)
    ).all()


def archive_owner_memory(
    session: Session,
    owner_user_id: str,
    memory_id: UUID,
) -> bool:
    """Soft-archive an owner's memory; never delete another owner's record."""
    owner_filter = (
        MemoryRecord.memory_metadata["owner_user_id"].as_string()
        == owner_user_id
    )
    item = session.scalar(
        select(MemoryRecord).where(
            MemoryRecord.id == memory_id,
            owner_filter,
            MemoryRecord.is_active.is_(True),
        )
    )
    if item is None:
        return False
    item.is_active = False
    return True


def build_cross_session_memory_context(
    session: Session,
    owner_user_id: str,
    user_text: str,
    exclude_conversation_id: UUID | None = None,
) -> str:
    """Retrieve relevant saved memories, prior chats, and trade-journal facts."""
    now = datetime.now(UTC)
    terms = _terms(user_text)
    sections: list[str] = []

    owner_filter = (
        MemoryRecord.memory_metadata["owner_user_id"].as_string()
        == owner_user_id
    )
    memory_query = select(MemoryRecord).where(
        owner_filter,
        MemoryRecord.is_active.is_(True),
        MemoryRecord.verification_status != "RETRACTED",
        or_(
            MemoryRecord.expires_at.is_(None),
            MemoryRecord.expires_at > now,
        ),
    )
    if terms:
        memory_query = memory_query.where(
            _matches(
                terms,
                MemoryRecord.title,
                MemoryRecord.content,
                MemoryRecord.summary,
            )
        )
    memories = session.scalars(
        memory_query.order_by(
            MemoryRecord.importance.desc(),
            MemoryRecord.updated_at.desc(),
        ).limit(_MAX_MEMORY_ITEMS)
    ).all()
    if memories:
        items = [
            f"- [{item.memory_type}; status={item.verification_status}; "
            f"saved={item.created_at.isoformat()}] "
            f"{item.title}: {item.content[:450]}"
            for item in memories
        ]
        sections.append(
            "OWNER-SAVED MEMORY (user-provided; not independently verified):\n"
            + "\n".join(items)
        )

    if terms:
        history_query = (
            select(AssistantMessage, AssistantConversation.title)
            .join(
                AssistantConversation,
                AssistantConversation.id == AssistantMessage.conversation_id,
            )
            .where(
                AssistantConversation.owner_user_id == owner_user_id,
                AssistantConversation.expires_at > now,
                _matches(
                    terms,
                    AssistantMessage.content,
                    AssistantConversation.title,
                ),
            )
        )
        if exclude_conversation_id is not None:
            history_query = history_query.where(
                AssistantConversation.id != exclude_conversation_id
            )
        history = session.execute(
            history_query.order_by(AssistantMessage.created_at.desc())
            .limit(_MAX_HISTORY_ITEMS)
        ).all()
        if history:
            items = [
                f"- [previous conversation: {title}; "
                f"{message.created_at.isoformat()}] "
                f"{message.role}: {message.content[:350]}"
                for message, title in history
            ]
            sections.append(
                "RELEVANT PRIOR CONVERSATIONS (historical context):\n"
                + "\n".join(items)
            )

        journal_query = select(TradeDecision).where(
            _matches(
                terms,
                TradeDecision.instrument,
                TradeDecision.strategy_name,
                TradeDecision.rationale,
            )
        )
        decisions = session.scalars(
            journal_query.order_by(TradeDecision.created_at.desc())
            .limit(_MAX_JOURNAL_ITEMS)
        ).all()
        if decisions:
            items = [
                f"- [{item.created_at.isoformat()}] {item.instrument} "
                f"{item.timeframe} / {item.strategy_name}: "
                f"{item.decision}; {item.rationale[:350]}"
                for item in decisions
            ]
            sections.append(
                "TRADE-JOURNAL DECISIONS (recorded, not a current signal):\n"
                + "\n".join(items)
            )

        trade_query = select(Trade).where(
            _matches(terms, Trade.instrument, Trade.strategy_name)
        )
        trades = session.scalars(
            trade_query.order_by(Trade.created_at.desc())
            .limit(_MAX_JOURNAL_ITEMS)
        ).all()
        if trades:
            items = [
                f"- [{item.created_at.isoformat()}] {item.instrument} "
                f"{item.timeframe} / {item.strategy_name}: "
                f"environment={item.environment}, status={item.status}, "
                f"side={item.side}, approval={item.approval_status}"
                for item in trades
            ]
            sections.append(
                "TRADE-JOURNAL RECORDS (historical; not execution authority):\n"
                + "\n".join(items)
            )

    if not sections:
        return ""
    context = "\n\n".join(sections)
    return context[:_MAX_CONTEXT_CHARACTERS]
