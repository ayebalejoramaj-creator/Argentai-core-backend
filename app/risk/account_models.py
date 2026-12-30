"""Owner-scoped account configuration used by risk assessment."""

from decimal import Decimal

from sqlalchemy import CheckConstraint, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin


class AccountSettings(TimestampMixin, Base):
    """Persist the owner's declared trading capital; risk limits remain policy-derived."""

    __tablename__ = "account_settings"
    __table_args__ = (
        CheckConstraint("capital > 0", name="positive_capital"),
        CheckConstraint("length(currency) = 3", name="three_letter_currency"),
    )

    owner_user_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    capital: Mapped[Decimal] = mapped_column(Numeric(24, 8), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="UGX")
