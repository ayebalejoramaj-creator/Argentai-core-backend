
from urllib.parse import urlparse

from app.news.providers import (
    EconomicEventData,
    NewsArticleData,
)


class NewsValidationError(ValueError):
    """Raised when incoming news data is invalid."""


def _validate_optional_timestamp(
    value,
    field_name: str,
) -> None:
    if value is not None:
        if value.tzinfo is None or value.utcoffset() is None:
            raise NewsValidationError(
                f"{field_name} must include a valid timezone."
            )


def _validate_optional_url(
    value: str | None,
    field_name: str,
) -> None:
    if value is None:
        return

    if not value.strip():
        raise NewsValidationError(
            f"{field_name} cannot be empty."
        )

    if len(value) > 2048:
        raise NewsValidationError(
            f"{field_name} must be 2048 characters or fewer."
        )

    parsed = urlparse(value.strip())
    if (
        parsed.scheme not in {"http", "https"}
        or not parsed.netloc
        or not parsed.hostname
        or parsed.username is not None
        or parsed.password is not None
    ):
        raise NewsValidationError(
            f"{field_name} must be a valid HTTP or HTTPS URL."
        )


def _validate_optional_identifier(
    value: str | None,
    field_name: str,
) -> None:
    if value is not None and not value.strip():
        raise NewsValidationError(
            f"{field_name} cannot be empty."
        )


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

    _validate_optional_identifier(
        article.external_id,
        "News external ID",
    )

    _validate_optional_timestamp(
        article.published_at,
        "News publication timestamp",
    )

    _validate_optional_timestamp(
        article.received_at,
        "News receipt timestamp",
    )

    _validate_optional_url(
        article.url,
        "News article URL",
    )
    _validate_optional_url(
        article.image_url,
        "News image URL",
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

    _validate_optional_identifier(
        event.external_id,
        "Economic event external ID",
    )

    _validate_optional_timestamp(
        event.scheduled_at,
        "Scheduled event timestamp",
    )

    _validate_optional_timestamp(
        event.published_at,
        "Economic event publication timestamp",
    )

    _validate_optional_timestamp(
        event.received_at,
        "Economic event receipt timestamp",
    )

    _validate_optional_timestamp(
        event.revision_published_at,
        "Revision publication timestamp",
    )

    _validate_optional_timestamp(
        event.moved_from,
        "Previous scheduled timestamp",
    )

    _validate_optional_timestamp(
        event.forecast_updated_at,
        "Forecast update timestamp",
    )

    _validate_optional_url(
        event.source_url,
        "Economic event source URL",
    )

    optional_text_fields = {
        "source confidence": event.source_confidence,
        "schedule status": event.schedule_status,
        "reference period": event.reference_period,
        "revised previous value": event.revised_previous_value,
    }

    for field_name, value in optional_text_fields.items():
        _validate_optional_identifier(value, field_name)

    if event.source_confidence is not None:
        allowed_confidence = {
            "official",
            "sources_agree",
            "single_source",
            "sources_disagree",
        }
        if event.source_confidence.lower() not in allowed_confidence:
            raise NewsValidationError(
                "Invalid economic event source confidence."
            )

    if event.schedule_status is not None:
        allowed_statuses = {
            "scheduled",
            "moved",
            "tentative",
        }
        if event.schedule_status.lower() not in allowed_statuses:
            raise NewsValidationError(
                "Invalid economic event schedule status."
            )

    if event.revision_published_at is not None:
        if event.revised_previous_value is None:
            raise NewsValidationError(
                "Revision publication timestamp requires "
                "a revised previous value."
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
