
from datetime import UTC, datetime
from enum import Enum

from sqlalchemy import (
    DateTime,
    Index,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy import Enum as SQLEnum
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin


class NewsCategory(str, Enum):
    CENTRAL_BANK = "central_bank"
    ECONOMIC_DATA = "economic_data"
    GEOPOLITICAL = "geopolitical"
    COMMODITIES = "commodities"
    FINANCIAL_MARKETS = "financial_markets"
    GOVERNMENT_POLICY = "government_policy"
    OTHER = "other"


class InformationStatus(str, Enum):
    UNVERIFIED = "unverified"
    VERIFIED = "verified"
    DISPUTED = "disputed"
    RETRACTED = "retracted"


class NewsArticle(Base, TimestampMixin):
    __tablename__ = "news_articles"

    id: Mapped[int] = mapped_column(primary_key=True)

    provider: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )

    external_id: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True,
    )

    headline: Mapped[str] = mapped_column(
        String(500),
        nullable=False,
    )

    summary: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    article_url: Mapped[str | None] = mapped_column(
        String(2048),
        nullable=True,
    )

    image_url: Mapped[str | None] = mapped_column(
        String(2048),
        nullable=True,
    )

    category: Mapped[NewsCategory] = mapped_column(
        SQLEnum(NewsCategory, name="news_category"),
        nullable=False,
    )

    status: Mapped[InformationStatus] = mapped_column(
        SQLEnum(InformationStatus, name="information_status"),
        default=InformationStatus.UNVERIFIED,
        nullable=False,
    )

    source_published_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    received_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        nullable=False,
    )

    __table_args__ = (
        Index(
            "ix_news_published_at",
            "source_published_at",
        ),
        UniqueConstraint(
            "provider",
            "external_id",
            name="uq_news_provider_external_id",
        ),
    )


class EconomicEvent(Base, TimestampMixin):
    __tablename__ = "economic_events"

    id: Mapped[int] = mapped_column(primary_key=True)

    provider: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )

    external_id: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True,
    )

    event_name: Mapped[str] = mapped_column(
        String(300),
        nullable=False,
    )

    country_code: Mapped[str | None] = mapped_column(
        String(10),
        nullable=True,
    )

    currency: Mapped[str | None] = mapped_column(
        String(10),
        nullable=True,
    )

    scheduled_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )

    actual_value: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
    )

    forecast_value: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
    )

    previous_value: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
    )

    impact_level: Mapped[str | None] = mapped_column(
        String(30),
        nullable=True,
    )

    # Original source and timing information
    source_published_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    source_url: Mapped[str | None] = mapped_column(
        String(2048),
        nullable=True,
    )

    received_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        nullable=False,
    )

    # Revision information
    revised_previous_value: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
    )

    revision_published_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    # Additional calendar provenance and schedule information
    source_confidence: Mapped[str | None] = mapped_column(
        String(50),
        nullable=True,
    )

    schedule_status: Mapped[str | None] = mapped_column(
        String(30),
        nullable=True,
    )

    moved_from: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    forecast_updated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    reference_period: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
    )

    __table_args__ = (
        Index(
            "ix_economic_events_scheduled_at",
            "scheduled_at",
        ),
        Index(
            "ix_economic_events_published_at",
            "source_published_at",
        ),
        UniqueConstraint(
            "provider",
            "external_id",
            name="uq_economic_event_provider_external_id",
        ),
    )
