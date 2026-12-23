"""Add versioned income goals.

Revision ID: a6f1c2d8e904
Revises: 7b9e2d4a6c81
Create Date: 2026-12-23
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "a6f1c2d8e904"
down_revision: Union[str, None] = "7b9e2d4a6c81"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "income_goals",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("supersedes_goal_id", sa.Uuid(), nullable=True),
        sa.Column("target_amount", sa.Numeric(precision=24, scale=8), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("period", sa.String(length=10), nullable=False),
        sa.Column("effective_from", sa.DateTime(timezone=True), nullable=False),
        sa.Column("effective_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_by", sa.String(length=100), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "target_amount > 0",
            name=op.f("ck_income_goals_positive_target_amount"),
        ),
        sa.CheckConstraint(
            "length(currency) = 3",
            name=op.f("ck_income_goals_three_letter_currency"),
        ),
        sa.CheckConstraint(
            "period IN ('DAILY', 'WEEKLY', 'MONTHLY', 'YEARLY')",
            name=op.f("ck_income_goals_valid_period"),
        ),
        sa.CheckConstraint(
            "effective_until IS NULL OR effective_until > effective_from",
            name=op.f("ck_income_goals_valid_effective_window"),
        ),
        sa.ForeignKeyConstraint(
            ["supersedes_goal_id"],
            ["income_goals.id"],
            name=op.f("fk_income_goals_supersedes_goal_id_income_goals"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_income_goals")),
    )
    op.create_index(
        "ix_income_goals_active_period",
        "income_goals",
        ["is_active", "period"],
        unique=False,
    )
    op.create_index(
        "ix_income_goals_created_at",
        "income_goals",
        ["created_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_income_goals_created_at", table_name="income_goals")
    op.drop_index("ix_income_goals_active_period", table_name="income_goals")
    op.drop_table("income_goals")
