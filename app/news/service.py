
from datetime import datetime

from app.news.ingestion import NewsIngestionService
from app.news.storage import NewsStorageService


class NewsService:
    """
    Coordinates news and economic-event collection,
    validation and database storage.
    """

    def __init__(
        self,
        ingestion: NewsIngestionService,
        storage: NewsStorageService,
    ) -> None:
        self.ingestion = ingestion
        self.storage = storage

    async def collect_and_store_news(
        self,
        provider_name: str,
        start: datetime,
        end: datetime,
    ) -> int:

        articles = await self.ingestion.collect_news(
            provider_name=provider_name,
            start=start,
            end=end,
        )

        return self.storage.save_articles(articles)

    async def collect_and_store_events(
        self,
        provider_name: str,
        start: datetime,
        end: datetime,
    ) -> int:

        events = await self.ingestion.collect_economic_events(
            provider_name=provider_name,
            start=start,
            end=end,
        )

        return self.storage.save_economic_events(events)
