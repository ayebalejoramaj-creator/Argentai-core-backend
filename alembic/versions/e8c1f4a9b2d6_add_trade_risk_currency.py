"""Add explicit currency to planned trade risk.

Revision ID: e8c1f4a9b2d6
Revises: d7a3c9e51f20
Create Date: 2026-12-24
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "e8c1f4a9b2d6"
down_revision: Union[str, None] = "d7a3c9e51f20"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Nullable for historical records: their risk currency cannot be inferred.
    op.add_column(
        "trades",
        sa.Column("risk_currency", sa.String(length=3), nullable=True),
    )
    op.create_check_constraint(
        op.f("ck_trades_risk_currency_length"),
        "trades",
        "risk_currency IS NULL OR length(risk_currency) = 3",
    )


def downgrade() -> None:
    op.drop_constraint(
        op.f("ck_trades_risk_currency_length"),
        "trades",
        type_="check",
    )
    op.drop_column("trades", "risk_currency")
