"""Add explicit currency to realised trade P&L.

Revision ID: d7a3c9e51f20
Revises: c4f8a1d2e6b9
Create Date: 2026-12-23
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "d7a3c9e51f20"
down_revision: Union[str, None] = "c4f8a1d2e6b9"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "trades",
        sa.Column("pnl_currency", sa.String(length=3), nullable=True),
    )
    op.create_check_constraint(
        op.f("ck_trades_pnl_currency_length"),
        "trades",
        "pnl_currency IS NULL OR length(pnl_currency) = 3",
    )


def downgrade() -> None:
    op.drop_constraint(
        op.f("ck_trades_pnl_currency_length"),
        "trades",
        type_="check",
    )
    op.drop_column("trades", "pnl_currency")
