
"""Add economic event provenance and revision fields.

Revision ID: 8c2f6a91d4b7
Revises: 593ef24b0f56
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "8c2f6a91d4b7"
down_revision: Union[str, None] = "593ef24b0f56"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "economic_events",
        sa.Column(
            "source_published_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
    )

    op.add_column(
        "economic_events",
        sa.Column(
            "source_url",
            sa.String(length=2048),
            nullable=True,
        ),
    )

    op.add_column(
        "economic_events",
        sa.Column(
            "received_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
    )

    op.alter_column(
        "economic_events",
        "received_at",
        server_default=None,
    )

    op.add_column(
        "economic_events",
        sa.Column(
            "revised_previous_value",
            sa.String(length=100),
            nullable=True,
        ),
    )

    op.add_column(
        "economic_events",
        sa.Column(
            "revision_published_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
    )

    op.create_index(
        "ix_economic_events_published_at",
        "economic_events",
        ["source_published_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        "ix_economic_events_published_at",
        table_name="economic_events",
    )

    op.drop_column(
        "economic_events",
        "revision_published_at",
    )

    op.drop_column(
        "economic_events",
        "revised_previous_value",
    )

    op.drop_column(
        "economic_events",
        "received_at",
    )

    op.drop_column(
        "economic_events",
        "source_url",
    )

    op.drop_column(
        "economic_events",
        "source_published_at",
    )
