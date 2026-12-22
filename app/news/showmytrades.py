
import math
from datetime import UTC, datetime
from typing import Any

import httpx

from app.news.providers import EconomicEventData, NewsArticleData


class ShowMyTradesCalendarProvider:
    """Fetches public economic-calendar events from ShowMyTrades."""

    BASE_URL = (
        "https://showmytrades.com/api/public/calendar/v1"
    )
    PROVIDER_NAME = "showmytrades"
    SUPPORTED_CURRENCIES = {
        "USD",
        "EUR",
        "GBP",
        "JPY",
        "AUD",
        "NZD",
        "CAD",
        "CHF",
        "CNY",
    }

    def __init__(self, timeout: float = 15.0) -> None:
        self.timeout = timeout

    @property
    def provider_name(self) -> str:
        return self.PROVIDER_NAME

    async def fetch_news(
        self,
        start: datetime,
        end: datetime,
    ) -> list[NewsArticleData]:
        """This adapter supplies economic events, not news articles."""

        return []

    async def fetch_economic_events(
        self,
        start: datetime,
        end: datetime,
    ) -> list[EconomicEventData]:
        self._validate_time_range(start, end)

        now = datetime.now(UTC)
        earliest_available = now.replace(microsecond=0)

        from_time = now.timestamp() - (6 * 60 * 60)
        earliest_available = datetime.fromtimestamp(
            from_time,
            UTC,
        )

        latest_available = now.timestamp() + (30 * 24 * 60 * 60)

        if start < earliest_available:
            raise ValueError(
                "ShowMyTrades only provides events from "
                "six hours before the current time."
            )

        if end.timestamp() > latest_available:
            raise ValueError(
                "ShowMyTrades supports a maximum window "
                "of 30 days ahead."
            )

        days = max(
            1,
            min(
                30,
                math.ceil((end - now).total_seconds() / 86400),
            ),
        )

        params = {
            "impact": "all",
            "days": str(days),
            "format": "json",
        }

        async with httpx.AsyncClient(
            timeout=self.timeout,
        ) as client:
            response = await client.get(
                self.BASE_URL,
                params=params,
            )
            response.raise_for_status()
            payload = response.json()

        if not isinstance(payload, dict):
            raise ValueError(
                "ShowMyTrades returned an invalid response."
            )

        raw_events = payload.get("events")

        if not isinstance(raw_events, list):
            raise ValueError(
                "ShowMyTrades response does not contain an event list."
            )

        received_at = datetime.now(UTC)
        events = []

        for raw_event in raw_events:
            if not isinstance(raw_event, dict):
                raise ValueError(
                    "ShowMyTrades returned an invalid event."
                )

            event = self._normalize_event(
                raw_event,
                received_at,
            )

            if start <= event.scheduled_at <= end:
                events.append(event)

        return sorted(
            events,
            key=lambda event: event.scheduled_at,
        )

    @classmethod
    def _normalize_event(
        cls,
        raw: dict[str, Any],
        received_at: datetime,
    ) -> EconomicEventData:
        currency = cls._optional_string(
            raw.get("currency")
        )

        if currency is None:
            raise ValueError(
                "ShowMyTrades event is missing its currency."
            )

        currency = currency.upper()

        if currency not in cls.SUPPORTED_CURRENCIES:
            raise ValueError(
                f"Unsupported ShowMyTrades currency: {currency}"
            )

        event_name = cls._optional_string(
            raw.get("title")
        )

        if event_name is None:
            raise ValueError(
                "ShowMyTrades event is missing its title."
            )

        scheduled_at = cls._parse_datetime(
            raw.get("time"),
            "event time",
            required=True,
        )

        moved_from = cls._parse_datetime(
            raw.get("moved_from"),
            "moved-from time",
        )

        forecast_updated_at = cls._parse_datetime(
            raw.get("forecast_updated_at"),
            "forecast update time",
        )

        impact = cls._optional_string(
            raw.get("impact")
        )

        if impact == "holiday":
            impact = "unknown"

        return EconomicEventData(
            provider=cls.PROVIDER_NAME,
            external_id=cls._optional_string(
                raw.get("id")
            ),
            event_name=event_name,
            country_code=None,
            currency=currency,
            scheduled_at=scheduled_at,
            actual_value=cls._optional_string(
                raw.get("actual")
            ),
            forecast_value=cls._optional_string(
                raw.get("forecast")
            ),
            previous_value=cls._optional_string(
                raw.get("previous")
            ),
            impact_level=impact,
            published_at=None,
            source_url=(
                "https://showmytrades.com/tools/economic-calendar"
            ),
            received_at=received_at,
            source_confidence=cls._optional_string(
                raw.get("confidence")
            ),
            schedule_status=cls._optional_string(
                raw.get("status")
            ),
            moved_from=moved_from,
            forecast_updated_at=forecast_updated_at,
            reference_period=cls._optional_string(
                raw.get("period")
            ),
        )

    @staticmethod
    def _optional_string(value: Any) -> str | None:
        if value is None:
            return None

        normalized = str(value).strip()

        return normalized or None

    @staticmethod
    def _parse_datetime(
        value: Any,
        field_name: str,
        required: bool = False,
    ) -> datetime | None:
        if value is None or value == "":
            if required:
                raise ValueError(
                    f"ShowMyTrades event is missing {field_name}."
                )
            return None

        try:
            parsed = datetime.fromisoformat(
                str(value).replace("Z", "+00:00")
            )
        except ValueError as exc:
            raise ValueError(
                f"ShowMyTrades returned an invalid {field_name}."
            ) from exc

        if parsed.tzinfo is None or parsed.utcoffset() is None:
            raise ValueError(
                f"ShowMyTrades {field_name} must include a timezone."
            )

        return parsed.astimezone(UTC)

    @staticmethod
    def _validate_time_range(
        start: datetime,
        end: datetime,
    ) -> None:
        if (
            start.tzinfo is None
            or start.utcoffset() is None
            or end.tzinfo is None
            or end.utcoffset() is None
        ):
            raise ValueError(
                "Collection time range must include timezones."
            )

        if start >= end:
            raise ValueError(
                "Start time must be earlier than end time."
            )
