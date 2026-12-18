
"""Add economic-event calendar metadata.

Revision ID: 7b9e2d4a6c81
Revises: 4d2b7c91a6e3
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "7b9e2d4a6c81"
down_revision: Union[str, None] = "4d2b7c91a6e3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "economic_events",
        sa.Column("source_confidence", sa.String(length=50), nullable=True),
    )
    op.add_column(
        "economic_events",
        sa.Column("schedule_status", sa.String(length=30), nullable=True),
    )
    op.add_column(
        "economic_events",
        sa.Column(
            "moved_from",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
    )
    op.add_column(
        "economic_events",
        sa.Column(
            "forecast_updated_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
    )
    op.add_column(
        "economic_events",
        sa.Column("reference_period", sa.String(length=100), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("economic_events", "reference_period")
    op.drop_column("economic_events", "forecast_updated_at")
    op.drop_column("economic_events", "moved_from")
    op.drop_column("economic_events", "schedule_status")
    op.drop_column("economic_events", "source_confidence")
