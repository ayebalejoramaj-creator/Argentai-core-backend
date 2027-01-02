"""Add private owner account capital settings."""

from alembic import op
import sqlalchemy as sa

revision = "b6e2a9d41c70"
down_revision = "a91d7c4e2b60"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "account_settings",
        sa.Column("owner_user_id", sa.String(length=128), nullable=False),
        sa.Column("capital", sa.Numeric(precision=24, scale=8), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("capital > 0", name=op.f("ck_account_settings_positive_capital")),
        sa.CheckConstraint("length(currency) = 3", name=op.f("ck_account_settings_three_letter_currency")),
        sa.PrimaryKeyConstraint("owner_user_id", name=op.f("pk_account_settings")),
    )


def downgrade() -> None:
    op.drop_table("account_settings")
