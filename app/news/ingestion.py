
from datetime import datetime

from app.news.providers import (
    EconomicEventData,
    NewsArticleData,
)
from app.news.registry import NewsProviderRegistry
from app.news.validation import (
    validate_economic_event,
    validate_news_article,
)


class NewsIngestionService:
    """
    Collects and validates news and economic events
    from registered providers.
    """

    def __init__(
        self,
        registry: NewsProviderRegistry,
    ) -> None:
        self.registry = registry

    async def collect_news(
        self,
        provider_name: str,
        start: datetime,
        end: datetime,
    ) -> list[NewsArticleData]:

        self._validate_time_range(start, end)

        provider = self.registry.get(provider_name)

        articles = await provider.fetch_news(start, end)

        return [
            validate_news_article(article)
            for article in articles
        ]

    async def collect_economic_events(
        self,
        provider_name: str,
        start: datetime,
        end: datetime,
    ) -> list[EconomicEventData]:

        self._validate_time_range(start, end)

        provider = self.registry.get(provider_name)

        events = await provider.fetch_economic_events(
            start,
            end,
        )

        return [
            validate_economic_event(event)
            for event in events
        ]

    @staticmethod
    def _validate_time_range(
        start: datetime,
        end: datetime,
    ) -> None:

        if start.tzinfo is None or end.tzinfo is None:
            raise ValueError(
                "Collection time range must include timezones."
            )

        if start >= end:
            raise ValueError(
                "Start time must be earlier than end time."
            )
