"""Add environment isolation to goals and capital accounting.

Revision ID: f2a7c9d1e5b3
Revises: e8b4c1d7a902
Create Date: 2026-12-24
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "f2a7c9d1e5b3"
down_revision: Union[str, None] = "e8b4c1d7a902"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


ENVIRONMENT_CHECK = "environment IS NULL OR environment IN ('DEMO', 'LIVE', 'BACKTEST')"


def upgrade() -> None:
    # NULL deliberately preserves historical records whose environment cannot
    # be established safely. New API writes always require an explicit scope.
    for table in ("income_goals", "capital_movements", "goal_evaluations"):
        op.add_column(table, sa.Column("environment", sa.String(length=20), nullable=True))
        op.create_check_constraint(
            op.f(f"ck_{table}_valid_environment"),
            table,
            ENVIRONMENT_CHECK,
        )

    op.create_index(
        "ix_capital_movements_environment_currency_time",
        "capital_movements",
        ["environment", "currency", "occurred_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        "ix_capital_movements_environment_currency_time",
        table_name="capital_movements",
    )
    for table in ("goal_evaluations", "capital_movements", "income_goals"):
        op.drop_constraint(op.f(f"ck_{table}_valid_environment"), table, type_="check")
        op.drop_column(table, "environment")
