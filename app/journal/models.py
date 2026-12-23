
import uuid
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    JSON,
    DateTime,
    ForeignKey,
    Index,
    Numeric,
    String,
    Text,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin


class TradeDecision(TimestampMixin, Base):
    __tablename__ = "trade_decisions"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )

    instrument: Mapped[str] = mapped_column(String(50), nullable=False)
    market: Mapped[str] = mapped_column(String(50), nullable=False)
    timeframe: Mapped[str] = mapped_column(String(30), nullable=False)

    strategy_name: Mapped[str] = mapped_column(String(100), nullable=False)
    strategy_version: Mapped[str] = mapped_column(String(50), nullable=False)

    decision: Mapped[str] = mapped_column(String(30), nullable=False)
    rationale: Mapped[str] = mapped_column(Text, nullable=False)
    confidence_score: Mapped[Decimal | None] = mapped_column(
        Numeric(6, 5),
        nullable=True,
    )

    proposed_entry: Mapped[Decimal | None] = mapped_column(
        Numeric(24, 10),
        nullable=True,
    )
    proposed_stop_loss: Mapped[Decimal | None] = mapped_column(
        Numeric(24, 10),
        nullable=True,
    )
    proposed_take_profit: Mapped[Decimal | None] = mapped_column(
        Numeric(24, 10),
        nullable=True,
    )

    analysis_context: Mapped[dict[str, Any]] = mapped_column(
        JSON,
        default=dict,
        nullable=False,
    )


class Trade(TimestampMixin, Base):
    __tablename__ = "trades"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )

    decision_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("trade_decisions.id", ondelete="SET NULL"),
        nullable=True,
    )

    instrument: Mapped[str] = mapped_column(String(50), nullable=False)
    market: Mapped[str] = mapped_column(String(50), nullable=False)
    timeframe: Mapped[str] = mapped_column(String(30), nullable=False)

    strategy_name: Mapped[str] = mapped_column(String(100), nullable=False)
    strategy_version: Mapped[str] = mapped_column(String(50), nullable=False)

    environment: Mapped[str] = mapped_column(String(20), nullable=False)
    side: Mapped[str] = mapped_column(String(10), nullable=False)
    status: Mapped[str] = mapped_column(String(30), nullable=False)

    entry_price: Mapped[Decimal | None] = mapped_column(
        Numeric(24, 10),
        nullable=True,
    )
    exit_price: Mapped[Decimal | None] = mapped_column(
        Numeric(24, 10),
        nullable=True,
    )
    stop_loss: Mapped[Decimal | None] = mapped_column(
        Numeric(24, 10),
        nullable=True,
    )
    take_profit: Mapped[Decimal | None] = mapped_column(
        Numeric(24, 10),
        nullable=True,
    )
    position_size: Mapped[Decimal | None] = mapped_column(
        Numeric(24, 10),
        nullable=True,
    )
    planned_risk_amount: Mapped[Decimal | None] = mapped_column(
        Numeric(24, 10),
        nullable=True,
    )
    risk_currency: Mapped[str | None] = mapped_column(
        String(3),
        nullable=True,
    )

    realized_pnl: Mapped[Decimal | None] = mapped_column(
        Numeric(24, 10),
        nullable=True,
    )

    pnl_currency: Mapped[str | None] = mapped_column(
        String(3),
        nullable=True,
    )
    result_r: Mapped[Decimal | None] = mapped_column(
        Numeric(12, 6),
        nullable=True,
    )

    approval_status: Mapped[str] = mapped_column(
        String(30),
        default="PENDING",
        nullable=False,
    )

    opened_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    closed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )


class TradeEvent(Base):
    __tablename__ = "trade_events"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )

    trade_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("trades.id", ondelete="CASCADE"),
        nullable=False,
    )

    event_type: Mapped[str] = mapped_column(String(50), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)

    event_data: Mapped[dict[str, Any]] = mapped_column(
        JSON,
        default=dict,
        nullable=False,
    )

    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        nullable=False,
    )


Index("ix_trade_decisions_instrument", TradeDecision.instrument)
Index("ix_trade_decisions_created_at", TradeDecision.created_at)
Index("ix_trades_instrument", Trade.instrument)
Index("ix_trades_environment_status", Trade.environment, Trade.status)
Index("ix_trades_opened_at", Trade.opened_at)
Index("ix_trade_events_trade_id", TradeEvent.trade_id)
Index("ix_trade_events_occurred_at", TradeEvent.occurred_at)
