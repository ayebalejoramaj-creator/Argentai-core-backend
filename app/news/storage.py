
from datetime import UTC, datetime

from sqlalchemy import func
from sqlalchemy.dialects.postgresql import insert as postgresql_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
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

    def _insert(self, model):
        get_bind = getattr(self.session, "get_bind", None)
        dialect = get_bind().dialect.name if callable(get_bind) else "postgresql"
        if dialect == "sqlite":
            return sqlite_insert(model)
        return postgresql_insert(model)

    def save_articles(
        self,
        articles: list[NewsArticleData],
    ) -> int:
        saved = 0

        for article in articles:
            received_at = article.received_at or datetime.now(UTC)

            statement = self._insert(NewsArticle).values(
                provider=article.provider,
                external_id=article.external_id,
                headline=article.headline,
                summary=article.summary,
                article_url=article.url,
                image_url=article.image_url,
                category=NewsCategory(article.category),
                source_published_at=article.published_at,
                received_at=received_at,
            )

            statement = statement.on_conflict_do_update(
                index_elements=[
                    NewsArticle.provider,
                    NewsArticle.external_id,
                ],
                set_={
                    "headline": statement.excluded.headline,
                    "summary": func.coalesce(
                        statement.excluded.summary,
                        NewsArticle.summary,
                    ),
                    "article_url": func.coalesce(
                        statement.excluded.article_url,
                        NewsArticle.article_url,
                    ),
                    "image_url": func.coalesce(
                        statement.excluded.image_url,
                        NewsArticle.image_url,
                    ),
                    "category": statement.excluded.category,
                    "source_published_at": func.coalesce(
                        statement.excluded.source_published_at,
                        NewsArticle.source_published_at,
                    ),
                    "received_at": statement.excluded.received_at,
                    "updated_at": func.now(),
                },
            )

            statement = statement.returning(NewsArticle.id)
            result = self.session.execute(statement)
            saved += len(result.scalars().all())

        self.session.flush()
        return saved

    def save_economic_events(
        self,
        events: list[EconomicEventData],
    ) -> int:
        saved = 0

        for event in events:
            received_at = event.received_at or datetime.now(UTC)

            statement = self._insert(EconomicEvent).values(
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
                source_published_at=event.published_at,
                source_url=event.source_url,
                received_at=received_at,
                revised_previous_value=event.revised_previous_value,
                revision_published_at=event.revision_published_at,
                source_confidence=event.source_confidence,
                schedule_status=event.schedule_status,
                moved_from=event.moved_from,
                forecast_updated_at=event.forecast_updated_at,
                reference_period=event.reference_period,
            )

            statement = statement.on_conflict_do_update(
                index_elements=[
                    EconomicEvent.provider,
                    EconomicEvent.external_id,
                ],
                set_={
                    "event_name": statement.excluded.event_name,
                    "country_code": func.coalesce(
                        statement.excluded.country_code,
                        EconomicEvent.country_code,
                    ),
                    "currency": func.coalesce(
                        statement.excluded.currency,
                        EconomicEvent.currency,
                    ),
                    "scheduled_at": statement.excluded.scheduled_at,
                    "actual_value": func.coalesce(
                        statement.excluded.actual_value,
                        EconomicEvent.actual_value,
                    ),
                    "forecast_value": func.coalesce(
                        statement.excluded.forecast_value,
                        EconomicEvent.forecast_value,
                    ),
                    "previous_value": func.coalesce(
                        statement.excluded.previous_value,
                        EconomicEvent.previous_value,
                    ),
                    "impact_level": func.coalesce(
                        statement.excluded.impact_level,
                        EconomicEvent.impact_level,
                    ),
                    "source_published_at": func.coalesce(
                        statement.excluded.source_published_at,
                        EconomicEvent.source_published_at,
                    ),
                    "source_url": func.coalesce(
                        statement.excluded.source_url,
                        EconomicEvent.source_url,
                    ),
                    "received_at": statement.excluded.received_at,
                    "revised_previous_value": func.coalesce(
                        statement.excluded.revised_previous_value,
                        EconomicEvent.revised_previous_value,
                    ),
                    "revision_published_at": func.coalesce(
                        statement.excluded.revision_published_at,
                        EconomicEvent.revision_published_at,
                    ),
                    "source_confidence": func.coalesce(
                        statement.excluded.source_confidence,
                        EconomicEvent.source_confidence,
                    ),
                    "schedule_status": func.coalesce(
                        statement.excluded.schedule_status,
                        EconomicEvent.schedule_status,
                    ),
                    "moved_from": func.coalesce(
                        statement.excluded.moved_from,
                        EconomicEvent.moved_from,
                    ),
                    "forecast_updated_at": func.coalesce(
                        statement.excluded.forecast_updated_at,
                        EconomicEvent.forecast_updated_at,
                    ),
                    "reference_period": func.coalesce(
                        statement.excluded.reference_period,
                        EconomicEvent.reference_period,
                    ),
                    "updated_at": func.now(),
                },
            )

            statement = statement.returning(EconomicEvent.id)
            result = self.session.execute(statement)
            saved += len(result.scalars().all())

        self.session.flush()
        return saved
