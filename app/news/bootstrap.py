
from app.news.ingestion import NewsIngestionService
from app.news.registry import NewsProviderRegistry
from app.news.showmytrades import ShowMyTradesCalendarProvider


def create_news_ingestion_service() -> NewsIngestionService:
    """Create the economic-news ingestion service and register providers."""

    registry = NewsProviderRegistry()
    registry.register(ShowMyTradesCalendarProvider())

    return NewsIngestionService(registry)
