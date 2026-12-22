
import asyncio
from datetime import UTC, datetime, timedelta

import pytest

from app.news.showmytrades import ShowMyTradesCalendarProvider


def test_normalizes_economic_event():
    received_at = datetime.now(UTC)

    event = ShowMyTradesCalendarProvider._normalize_event(
        {
            "id": "event-123",
            "title": "US CPI",
            "currency": "USD",
            "time": "2026-12-19T13:30:00Z",
            "impact": "high",
            "actual": "3.1%",
            "forecast": "3.0%",
            "previous": "2.9%",
            "confidence": "official",
            "status": "scheduled",
            "period": "November 2026",
        },
        received_at,
    )

    assert event.provider == "showmytrades"
    assert event.external_id == "event-123"
    assert event.event_name == "US CPI"
    assert event.currency == "USD"
    assert event.impact_level == "high"
    assert event.actual_value == "3.1%"
    assert event.forecast_value == "3.0%"
    assert event.previous_value == "2.9%"
    assert event.source_confidence == "official"
    assert event.schedule_status == "scheduled"
    assert event.source_url == (
        "https://showmytrades.com/tools/economic-calendar"
    )
    assert event.reference_period == "November 2026"
    assert event.received_at == received_at


def test_normalizes_holiday_impact_as_unknown():
    event = ShowMyTradesCalendarProvider._normalize_event(
        {
            "title": "Public Holiday",
            "currency": "GBP",
            "time": "2026-12-25T00:00:00Z",
            "impact": "holiday",
        },
        datetime.now(UTC),
    )

    assert event.impact_level == "unknown"


def test_rejects_unsupported_currency():
    with pytest.raises(ValueError, match="Unsupported"):
        ShowMyTradesCalendarProvider._normalize_event(
            {
                "title": "Test event",
                "currency": "XYZ",
                "time": "2026-12-19T13:30:00Z",
            },
            datetime.now(UTC),
        )


def test_rejects_event_without_timezone():
    with pytest.raises(ValueError, match="timezone"):
        ShowMyTradesCalendarProvider._normalize_event(
            {
                "title": "Test event",
                "currency": "USD",
                "time": "2026-12-19T13:30:00",
            },
            datetime.now(UTC),
        )


def test_rejects_invalid_collection_range():
    provider = ShowMyTradesCalendarProvider()

    start = datetime.now(UTC)
    end = start - timedelta(hours=1)

    with pytest.raises(ValueError, match="earlier"):
        asyncio.run(
            provider.fetch_economic_events(start, end)
        )


def test_fetches_and_filters_events(monkeypatch):
    now = datetime.now(UTC)
    start = now - timedelta(minutes=5)
    end = now + timedelta(days=1)

    included_time = now + timedelta(hours=2)
    excluded_time = now + timedelta(days=2)

    payload = {
        "events": [
            {
                "id": "included",
                "title": "US CPI",
                "currency": "USD",
                "time": included_time.isoformat(),
                "impact": "high",
            },
            {
                "id": "excluded",
                "title": "Future event",
                "currency": "EUR",
                "time": excluded_time.isoformat(),
                "impact": "medium",
            },
        ]
    }

    class FakeResponse:
        def raise_for_status(self):
            pass

        def json(self):
            return payload

    class FakeClient:
        def __init__(self, **kwargs):
            self.params = None

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            pass

        async def get(self, url, params):
            self.params = params
            return FakeResponse()

    monkeypatch.setattr(
        "app.news.showmytrades.httpx.AsyncClient",
        FakeClient,
    )

    provider = ShowMyTradesCalendarProvider()

    events = asyncio.run(
        provider.fetch_economic_events(start, end)
    )

    assert len(events) == 1
    assert events[0].external_id == "included"
    assert events[0].event_name == "US CPI"
    assert events[0].currency == "USD"
    assert events[0].provider == "showmytrades"
    assert events[0].received_at is not None
