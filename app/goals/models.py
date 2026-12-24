"""Goal targets, capital movements, and immutable evaluation snapshots."""

import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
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


class IncomeGoal(TimestampMixin, Base):
    """An auditable monetary target, optionally derived from capital growth."""

    __tablename__ = "income_goals"
    __table_args__ = (
        CheckConstraint("target_amount > 0", name="positive_target_amount"),
        CheckConstraint("length(currency) = 3", name="three_letter_currency"),
        CheckConstraint(
            "environment IS NULL OR environment IN ('DEMO', 'LIVE', 'BACKTEST')",
            name="valid_environment",
        ),
        CheckConstraint(
            "period IN ('DAILY', 'WEEKLY', 'MONTHLY', 'YEARLY')",
            name="valid_period",
        ),
        CheckConstraint(
            "effective_until IS NULL OR effective_until > effective_from",
            name="valid_effective_window",
        ),
        CheckConstraint(
            "(opening_capital IS NULL) = (target_rate IS NULL)",
            name="paired_growth_basis",
        ),
        CheckConstraint(
            "opening_capital IS NULL OR opening_capital > 0",
            name="positive_opening_capital",
        ),
        CheckConstraint(
            "target_rate IS NULL OR target_rate > 0",
            name="positive_target_rate",
        ),
        Index("ix_income_goals_active_period", "is_active", "period"),
        Index("ix_income_goals_created_at", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    supersedes_goal_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("income_goals.id", ondelete="RESTRICT"),
        nullable=True,
    )
    target_amount: Mapped[Decimal] = mapped_column(Numeric(24, 8), nullable=False)
    opening_capital: Mapped[Decimal | None] = mapped_column(
        Numeric(24, 8),
        nullable=True,
    )
    target_rate: Mapped[Decimal | None] = mapped_column(
        Numeric(12, 8),
        nullable=True,
    )
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    environment: Mapped[str | None] = mapped_column(String(20), nullable=True)
    period: Mapped[str] = mapped_column(String(10), nullable=False)
    effective_from: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )
    effective_until: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_by: Mapped[str] = mapped_column(String(100), nullable=False)


class CapitalMovement(TimestampMixin, Base):
    """A deposit or withdrawal; trading P&L remains recorded on Trade."""

    __tablename__ = "capital_movements"
    __table_args__ = (
        CheckConstraint(
            "movement_type IN ('DEPOSIT', 'PROFIT_WITHDRAWAL', 'CAPITAL_WITHDRAWAL')",
            name="valid_movement_type",
        ),
        CheckConstraint("amount > 0", name="positive_amount"),
        CheckConstraint("length(currency) = 3", name="three_letter_currency"),
        CheckConstraint(
            "environment IS NULL OR environment IN ('DEMO', 'LIVE', 'BACKTEST')",
            name="valid_environment",
        ),
        Index("ix_capital_movements_occurred_at", "occurred_at"),
        Index("ix_capital_movements_currency_occurred_at", "currency", "occurred_at"),
        Index(
            "ix_capital_movements_environment_currency_time",
            "environment",
            "currency",
            "occurred_at",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    movement_type: Mapped[str] = mapped_column(String(20), nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(24, 8), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    environment: Mapped[str | None] = mapped_column(String(20), nullable=True)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_by: Mapped[str] = mapped_column(String(100), nullable=False)
    reference: Mapped[str | None] = mapped_column(String(150), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)


class GoalEvaluation(Base):
    """A point-in-time snapshot of goal performance and capital movement."""

    __tablename__ = "goal_evaluations"
    __table_args__ = (
        CheckConstraint("opening_capital >= 0", name="nonnegative_opening_capital"),
        CheckConstraint("target_amount > 0", name="positive_target_amount"),
        CheckConstraint(
            "profit_withdrawals >= 0",
            name="nonnegative_profit_withdrawals",
        ),
        CheckConstraint(
            "capital_withdrawals >= 0",
            name="nonnegative_capital_withdrawals",
        ),
        CheckConstraint("deposits >= 0", name="nonnegative_deposits"),
        CheckConstraint("period_end > period_start", name="valid_period_window"),
        CheckConstraint("length(currency) = 3", name="three_letter_currency"),
        CheckConstraint(
            "environment IS NULL OR environment IN ('DEMO', 'LIVE', 'BACKTEST')",
            name="valid_environment",
        ),
        Index("ix_goal_evaluations_goal_evaluated_at", "goal_id", "evaluated_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    goal_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("income_goals.id", ondelete="RESTRICT"),
        nullable=False,
    )
    period_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    period_end: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    opening_capital: Mapped[Decimal] = mapped_column(Numeric(24, 8), nullable=False)
    target_amount: Mapped[Decimal] = mapped_column(Numeric(24, 8), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    environment: Mapped[str | None] = mapped_column(String(20), nullable=True)
    realized_pnl: Mapped[Decimal] = mapped_column(Numeric(24, 8), nullable=False)
    deposits: Mapped[Decimal] = mapped_column(Numeric(24, 8), nullable=False)
    profit_withdrawals: Mapped[Decimal] = mapped_column(Numeric(24, 8), nullable=False)
    capital_withdrawals: Mapped[Decimal] = mapped_column(Numeric(24, 8), nullable=False)
    closing_capital: Mapped[Decimal] = mapped_column(Numeric(24, 8), nullable=False)
    target_met: Mapped[bool] = mapped_column(Boolean, nullable=False)
    evaluated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    evaluated_by: Mapped[str] = mapped_column(String(100), nullable=False)
