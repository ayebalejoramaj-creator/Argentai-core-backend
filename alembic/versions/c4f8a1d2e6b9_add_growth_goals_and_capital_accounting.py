"""Add growth-based income goals and capital accounting.

Revision ID: c4f8a1d2e6b9
Revises: 7b9e2d4a6c81
Create Date: 2026-12-23
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "c4f8a1d2e6b9"
down_revision: Union[str, None] = "7b9e2d4a6c81"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "income_goals",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("supersedes_goal_id", sa.Uuid(), nullable=True),
        sa.Column("target_amount", sa.Numeric(24, 8), nullable=False),
        sa.Column("opening_capital", sa.Numeric(24, 8), nullable=True),
        sa.Column("target_rate", sa.Numeric(12, 8), nullable=True),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("period", sa.String(10), nullable=False),
        sa.Column("effective_from", sa.DateTime(timezone=True), nullable=False),
        sa.Column("effective_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_by", sa.String(100), nullable=False),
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
        sa.CheckConstraint(
            "(opening_capital IS NULL) = (target_rate IS NULL)",
            name=op.f("ck_income_goals_paired_growth_basis"),
        ),
        sa.CheckConstraint(
            "opening_capital IS NULL OR opening_capital > 0",
            name=op.f("ck_income_goals_positive_opening_capital"),
        ),
        sa.CheckConstraint(
            "target_rate IS NULL OR target_rate > 0",
            name=op.f("ck_income_goals_positive_target_rate"),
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

    op.create_table(
        "capital_movements",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("movement_type", sa.String(20), nullable=False),
        sa.Column("amount", sa.Numeric(24, 8), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_by", sa.String(100), nullable=False),
        sa.Column("reference", sa.String(150), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "movement_type IN ('DEPOSIT', 'PROFIT_WITHDRAWAL', 'CAPITAL_WITHDRAWAL')",
            name=op.f("ck_capital_movements_valid_movement_type"),
        ),
        sa.CheckConstraint(
            "amount > 0",
            name=op.f("ck_capital_movements_positive_amount"),
        ),
        sa.CheckConstraint(
            "length(currency) = 3",
            name=op.f("ck_capital_movements_three_letter_currency"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_capital_movements")),
    )
    op.create_index(
        "ix_capital_movements_occurred_at",
        "capital_movements",
        ["occurred_at"],
        unique=False,
    )
    op.create_index(
        "ix_capital_movements_currency_occurred_at",
        "capital_movements",
        ["currency", "occurred_at"],
        unique=False,
    )

    op.create_table(
        "goal_evaluations",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("goal_id", sa.Uuid(), nullable=False),
        sa.Column("period_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("period_end", sa.DateTime(timezone=True), nullable=False),
        sa.Column("opening_capital", sa.Numeric(24, 8), nullable=False),
        sa.Column("target_amount", sa.Numeric(24, 8), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("realized_pnl", sa.Numeric(24, 8), nullable=False),
        sa.Column("deposits", sa.Numeric(24, 8), nullable=False),
        sa.Column("profit_withdrawals", sa.Numeric(24, 8), nullable=False),
        sa.Column("capital_withdrawals", sa.Numeric(24, 8), nullable=False),
        sa.Column("closing_capital", sa.Numeric(24, 8), nullable=False),
        sa.Column("target_met", sa.Boolean(), nullable=False),
        sa.Column("evaluated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("evaluated_by", sa.String(100), nullable=False),
        sa.CheckConstraint(
            "opening_capital >= 0",
            name=op.f("ck_goal_evaluations_nonnegative_opening_capital"),
        ),
        sa.CheckConstraint(
            "target_amount > 0",
            name=op.f("ck_goal_evaluations_positive_target_amount"),
        ),
        sa.CheckConstraint(
            "profit_withdrawals >= 0",
            name=op.f("ck_goal_evaluations_nonnegative_profit_withdrawals"),
        ),
        sa.CheckConstraint(
            "capital_withdrawals >= 0",
            name=op.f("ck_goal_evaluations_nonnegative_capital_withdrawals"),
        ),
        sa.CheckConstraint(
            "deposits >= 0",
            name=op.f("ck_goal_evaluations_nonnegative_deposits"),
        ),
        sa.CheckConstraint(
            "period_end > period_start",
            name=op.f("ck_goal_evaluations_valid_period_window"),
        ),
        sa.CheckConstraint(
            "length(currency) = 3",
            name=op.f("ck_goal_evaluations_three_letter_currency"),
        ),
        sa.ForeignKeyConstraint(
            ["goal_id"],
            ["income_goals.id"],
            name=op.f("fk_goal_evaluations_goal_id_income_goals"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_goal_evaluations")),
    )
    op.create_index(
        "ix_goal_evaluations_goal_evaluated_at",
        "goal_evaluations",
        ["goal_id", "evaluated_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        "ix_goal_evaluations_goal_evaluated_at",
        table_name="goal_evaluations",
    )
    op.drop_table("goal_evaluations")
    op.drop_index(
        "ix_capital_movements_currency_occurred_at",
        table_name="capital_movements",
    )
    op.drop_index(
        "ix_capital_movements_occurred_at",
        table_name="capital_movements",
    )
    op.drop_table("capital_movements")
    op.drop_index("ix_income_goals_created_at", table_name="income_goals")
    op.drop_index("ix_income_goals_active_period", table_name="income_goals")
    op.drop_table("income_goals")
