from app.news.ingestion import NewsIngestionService
from app.news.official_rss import OfficialRssNewsProvider
from app.news.registry import NewsProviderRegistry
from app.news.showmytrades import ShowMyTradesCalendarProvider


def create_news_ingestion_service() -> NewsIngestionService:
    """Create the news ingestion service and register free public providers."""

    registry = NewsProviderRegistry()
    registry.register(ShowMyTradesCalendarProvider())
    registry.register(OfficialRssNewsProvider())

    return NewsIngestionService(registry)
