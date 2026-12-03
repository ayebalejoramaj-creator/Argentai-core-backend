
from app.news.providers import (
    EconomicEventData,
    NewsArticleData,
)


class NewsValidationError(ValueError):
    """Raised when incoming news data is invalid."""


def validate_news_article(
    article: NewsArticleData,
) -> NewsArticleData:
    if not article.provider.strip():
        raise NewsValidationError(
            "News provider cannot be empty."
        )

    if not article.headline.strip():
        raise NewsValidationError(
            "News headline cannot be empty."
        )

    if not article.category.strip():
        raise NewsValidationError(
            "News category cannot be empty."
        )

    if article.published_at is not None:
        if article.published_at.tzinfo is None:
            raise NewsValidationError(
                "Publication timestamp must include a timezone."
            )

    return article


def validate_economic_event(
    event: EconomicEventData,
) -> EconomicEventData:
    if not event.provider.strip():
        raise NewsValidationError(
            "Economic event provider cannot be empty."
        )

    if not event.event_name.strip():
        raise NewsValidationError(
            "Economic event name cannot be empty."
        )

    if event.scheduled_at.tzinfo is None:
        raise NewsValidationError(
            "Scheduled event timestamp must include a timezone."
        )

    if event.impact_level is not None:
        allowed_levels = {
            "low",
            "medium",
            "high",
            "unknown",
        }

        if event.impact_level.lower() not in allowed_levels:
            raise NewsValidationError(
                "Invalid economic event impact level."
            )

    return event
