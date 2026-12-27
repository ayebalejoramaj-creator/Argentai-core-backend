
from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class NewsArticleData:
    provider: str
    external_id: str | None
    headline: str
    summary: str | None
    url: str | None
    published_at: datetime | None
    category: str
    received_at: datetime | None = None
    image_url: str | None = None


@dataclass(frozen=True)
class EconomicEventData:
    provider: str
    external_id: str | None
    event_name: str
    country_code: str | None
    currency: str | None
    scheduled_at: datetime
    actual_value: str | None = None
    forecast_value: str | None = None
    previous_value: str | None = None
    impact_level: str | None = None

    # Source and timing information
    published_at: datetime | None = None
    source_url: str | None = None
    received_at: datetime | None = None

    # Information about revisions to previously released figures
    revised_previous_value: str | None = None
    revision_published_at: datetime | None = None

    # Additional calendar provenance and schedule information
    source_confidence: str | None = None
    schedule_status: str | None = None
    moved_from: datetime | None = None
    forecast_updated_at: datetime | None = None
    reference_period: str | None = None


class NewsProviderAdapter(ABC):
    """Common interface for all Argentai news providers."""

    @property
    @abstractmethod
    def provider_name(self) -> str:
        pass

    @abstractmethod
    async def fetch_news(
        self,
        start: datetime,
        end: datetime,
    ) -> list[NewsArticleData]:
        pass

    @abstractmethod
    async def fetch_economic_events(
        self,
        start: datetime,
        end: datetime,
    ) -> list[EconomicEventData]:
        pass
