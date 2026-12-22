
from dataclasses import replace
from datetime import UTC, datetime

import pytest

from app.news.providers import EconomicEventData
from app.news.validation import (
    NewsValidationError,
    validate_economic_event,
)


@pytest.fixture
def valid_event():
    return EconomicEventData(
        provider="showmytrades",
        external_id="event-123",
        event_name="US CPI",
        country_code="US",
        currency="USD",
        scheduled_at=datetime(2026, 12, 19, 13, 30, tzinfo=UTC),
        source_confidence="official",
        schedule_status="scheduled",
        moved_from=datetime(2026, 12, 19, 12, 30, tzinfo=UTC),
        forecast_updated_at=datetime(2026, 12, 18, 10, 0, tzinfo=UTC),
        reference_period="November 2026",
    )


def test_accepts_valid_calendar_metadata(valid_event):
    result = validate_economic_event(valid_event)

    assert result.source_confidence == "official"
    assert result.schedule_status == "scheduled"
    assert result.reference_period == "November 2026"


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        (
            "moved_from",
            datetime(2026, 12, 19, 12, 30),
            "Previous scheduled timestamp",
        ),
        (
            "forecast_updated_at",
            datetime(2026, 12, 18, 10, 0),
            "Forecast update timestamp",
        ),
    ],
)
def test_rejects_calendar_timestamps_without_timezone(
    valid_event,
    field,
    value,
    message,
):
    event = replace(valid_event, **{field: value})

    with pytest.raises(NewsValidationError, match=message):
        validate_economic_event(event)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("source_confidence", " "),
        ("schedule_status", ""),
        ("reference_period", " "),
    ],
)
def test_rejects_empty_calendar_metadata(
    valid_event,
    field,
    value,
):
    event = replace(valid_event, **{field: value})

    with pytest.raises(NewsValidationError):
        validate_economic_event(event)


def test_accepts_missing_optional_calendar_metadata(valid_event):
    event = replace(
        valid_event,
        source_confidence=None,
        schedule_status=None,
        moved_from=None,
        forecast_updated_at=None,
        reference_period=None,
    )

    assert validate_economic_event(event) == event

@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        (
            "source_confidence",
            "guesswork",
            "source confidence",
        ),
        (
            "schedule_status",
            "cancelled",
            "schedule status",
        ),
    ],
)
def test_rejects_unknown_calendar_provenance_values(
    valid_event,
    field,
    value,
    message,
):
    event = replace(valid_event, **{field: value})

    with pytest.raises(NewsValidationError, match=message):
        validate_economic_event(event)

