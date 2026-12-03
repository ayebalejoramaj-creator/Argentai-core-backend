
from datetime import UTC, datetime
from decimal import Decimal
from enum import Enum

from sqlalchemy import (
    DateTime,
    Index,
    Numeric,
    String,
    UniqueConstraint,
)
from sqlalchemy import Enum as SQLEnum
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin


class MarketDataProvider(str, Enum):
    ALPHA_VANTAGE = "alpha_vantage"
    TWELVE_DATA = "twelve_data"
    OANDA = "oanda"
    FXCM = "fxcm"
    OTHER = "other"


class MarketDataType(str, Enum):
    TICK = "tick"
    CANDLE = "candle"
    QUOTE = "quote"


class CandleTimeframe(str, Enum):
    M1 = "1m"
    M5 = "5m"
    M15 = "15m"
    M30 = "30m"
    H1 = "1h"
    H4 = "4h"
    D1 = "1d"
    W1 = "1w"
    MN1 = "1mo"


class MarketDataRecord(Base, TimestampMixin):
    __tablename__ = "market_data_records"

    id: Mapped[int] = mapped_column(primary_key=True)

    provider: Mapped[MarketDataProvider] = mapped_column(
        SQLEnum(MarketDataProvider, name="market_data_provider"),
        nullable=False,
    )

    instrument: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        index=True,
    )

    data_type: Mapped[MarketDataType] = mapped_column(
        SQLEnum(MarketDataType, name="market_data_type"),
        nullable=False,
    )

    timeframe: Mapped[str | None] = mapped_column(
        String(10),
        nullable=True,
    )

    recorded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )

    received_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        nullable=False,
    )

    open_price: Mapped[Decimal | None] = mapped_column(
        Numeric(20, 10),
        nullable=True,
    )

    high_price: Mapped[Decimal | None] = mapped_column(
        Numeric(20, 10),
        nullable=True,
    )

    low_price: Mapped[Decimal | None] = mapped_column(
        Numeric(20, 10),
        nullable=True,
    )

    close_price: Mapped[Decimal | None] = mapped_column(
        Numeric(20, 10),
        nullable=True,
    )

    bid_price: Mapped[Decimal | None] = mapped_column(
        Numeric(20, 10),
        nullable=True,
    )

    ask_price: Mapped[Decimal | None] = mapped_column(
        Numeric(20, 10),
        nullable=True,
    )

    volume: Mapped[Decimal | None] = mapped_column(
        Numeric(24, 8),
        nullable=True,
    )

    source_reference: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True,
    )

    __table_args__ = (
        Index(
            "ix_market_data_instrument_recorded",
            "instrument",
            "recorded_at",
        ),
        UniqueConstraint(
            "provider",
            "instrument",
            "data_type",
            "timeframe",
            "recorded_at",
            name="uq_market_data_observation",
        ),
    )
