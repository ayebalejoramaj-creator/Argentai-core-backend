
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.news.models import (
    EconomicEvent,
    NewsArticle,
    NewsCategory,
)
from app.news.providers import (
    EconomicEventData,
    NewsArticleData,
)


class NewsStorageService:
    """
    Persists validated news articles and economic events
    in Argentai's shared PostgreSQL database.
    """

    def __init__(self, session: Session) -> None:
        self.session = session

    def save_articles(
        self,
        articles: list[NewsArticleData],
    ) -> int:
        saved = 0

        for article in articles:
            statement = (
                insert(NewsArticle)
                .values(
                    provider=article.provider,
                    external_id=article.external_id,
                    headline=article.headline,
                    summary=article.summary,
                    article_url=article.url,
                    category=NewsCategory(article.category),
                    source_published_at=article.published_at,
                )
                .on_conflict_do_nothing(
                    constraint="uq_news_provider_external_id"
                )
            )

            result = self.session.execute(statement)
            saved += result.rowcount or 0

        self.session.flush()
        return saved

    def save_economic_events(
        self,
        events: list[EconomicEventData],
    ) -> int:
        saved = 0

        for event in events:
            statement = (
                insert(EconomicEvent)
                .values(
                    provider=event.provider,
                    external_id=event.external_id,
                    event_name=event.event_name,
                    country_code=event.country_code,
                    currency=event.currency,
                    scheduled_at=event.scheduled_at,
                    actual_value=event.actual_value,
                    forecast_value=event.forecast_value,
                    previous_value=event.previous_value,
                    impact_level=event.impact_level,
                )
                .on_conflict_do_nothing(
                    constraint="uq_economic_event_provider_external_id"
                )
            )

            result = self.session.execute(statement)
            saved += result.rowcount or 0

        self.session.flush()
        return saved
