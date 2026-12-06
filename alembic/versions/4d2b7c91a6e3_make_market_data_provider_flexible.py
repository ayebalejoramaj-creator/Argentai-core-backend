
"""Make market-data provider identifiers flexible.

Revision ID: 4d2b7c91a6e3
Revises: 8c2f6a91d4b7
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = "4d2b7c91a6e3"
down_revision: Union[str, None] = "8c2f6a91d4b7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


OLD_PROVIDER_VALUES = (
    "ALPHA_VANTAGE",
    "TWELVE_DATA",
    "OANDA",
    "FXCM",
    "OTHER",
)


def upgrade() -> None:
    op.alter_column(
        "market_data_records",
        "provider",
        existing_type=postgresql.ENUM(
            *OLD_PROVIDER_VALUES,
            name="market_data_provider",
        ),
        type_=sa.String(length=100),
        existing_nullable=False,
        postgresql_using="lower(provider::text)",
    )

    postgresql.ENUM(
        *OLD_PROVIDER_VALUES,
        name="market_data_provider",
    ).drop(op.get_bind(), checkfirst=True)


def downgrade() -> None:
    unsupported = op.get_bind().execute(
        sa.text(
            """
            SELECT DISTINCT provider
            FROM market_data_records
            WHERE upper(provider) NOT IN :known_values
            """
        ).bindparams(
            sa.bindparam("known_values", expanding=True)
        ),
        {"known_values": OLD_PROVIDER_VALUES},
    ).scalars().all()

    if unsupported:
        raise RuntimeError(
            "Cannot downgrade because custom market-data "
            f"provider identifiers exist: {unsupported}"
        )

    provider_enum = postgresql.ENUM(
        *OLD_PROVIDER_VALUES,
        name="market_data_provider",
    )
    provider_enum.create(op.get_bind(), checkfirst=True)

    op.alter_column(
        "market_data_records",
        "provider",
        existing_type=sa.String(length=100),
        type_=provider_enum,
        existing_nullable=False,
        postgresql_using="upper(provider)::market_data_provider",
    )
