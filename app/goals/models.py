"""Persistent income-goal targets with an auditable revision chain."""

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
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin


class IncomeGoal(TimestampMixin, Base):
    """An owner-defined income target; changing a goal creates a new revision."""

    __tablename__ = "income_goals"
    __table_args__ = (
        CheckConstraint(
            "target_amount > 0",
            name="positive_target_amount",
        ),
        CheckConstraint(
            "length(currency) = 3",
            name="three_letter_currency",
        ),
        CheckConstraint(
            "period IN ('DAILY', 'WEEKLY', 'MONTHLY', 'YEARLY')",
            name="valid_period",
        ),
        CheckConstraint(
            "effective_until IS NULL OR effective_until > effective_from",
            name="valid_effective_window",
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
    target_amount: Mapped[Decimal] = mapped_column(
        Numeric(24, 8),
        nullable=False,
    )
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    period: Mapped[str] = mapped_column(String(10), nullable=False)
    effective_from: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )
    effective_until: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean,
        default=True,
        nullable=False,
    )
    created_by: Mapped[str] = mapped_column(String(100), nullable=False)
