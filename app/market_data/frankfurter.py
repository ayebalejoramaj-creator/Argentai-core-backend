
from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import Decimal, InvalidOperation
from typing import Any

import httpx


@dataclass(frozen=True)
class ReferenceRate:
    """A dated reference rate, never an executable market quote."""

    base: str
    quote: str
    rate: Decimal
    rate_date: date
    received_at: datetime
    provider_name: str
    source_reference: str


class FrankfurterReferenceRateProvider:
    """Client for Frankfurter's free daily reference-rate API."""

    BASE_URL = "https://api.frankfurter.dev/v2"
    REQUEST_TIMEOUT = 15.0
    PROVIDER_NAME = "frankfurter"

    def __init__(
        self,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self.client = client

    async def fetch_latest_rates(
        self,
        base: str = "EUR",
        quotes: list[str] | None = None,
    ) -> list[ReferenceRate]:
        normalized_base = self._validate_currency(base)
        normalized_quotes = self._validate_quotes(
            quotes, normalized_base
        )

        params: dict[str, str] = {"base": normalized_base}
        if normalized_quotes:
            params["quotes"] = ",".join(normalized_quotes)

        payload = await self._get_rates(params)
        return self._parse_rates(payload)

    async def _get_rates(
        self,
        params: dict[str, str],
    ) -> Any:
        if self.client is not None:
            response = await self.client.get(
                f"{self.BASE_URL}/rates",
                params=params,
                timeout=self.REQUEST_TIMEOUT,
            )
        else:
            async with httpx.AsyncClient(
                timeout=self.REQUEST_TIMEOUT,
                headers={"User-Agent": "Argentai/0.1.0"},
            ) as client:
                response = await client.get(
                    f"{self.BASE_URL}/rates",
                    params=params,
                )

        response.raise_for_status()
        payload = response.json()

        if not isinstance(payload, list):
            raise RuntimeError(
                "Frankfurter returned an unexpected rates response."
            )

        return payload

    def _parse_rates(
        self,
        payload: list[Any],
    ) -> list[ReferenceRate]:
        received_at = datetime.now(UTC)
        rates: list[ReferenceRate] = []

        for item in payload:
            if not isinstance(item, dict):
                raise RuntimeError(
                    "Frankfurter returned an invalid rate record."
                )

            try:
                base = self._validate_currency(item["base"])
                quote = self._validate_currency(item["quote"])
                rate = Decimal(str(item["rate"]))
                rate_date = date.fromisoformat(item["date"])
            except (
                KeyError,
                ValueError,
                TypeError,
                InvalidOperation,
            ) as exc:
                raise RuntimeError(
                    "Frankfurter returned an incomplete rate record."
                ) from exc

            if rate <= 0:
                raise RuntimeError(
                    "Frankfurter returned a non-positive exchange rate."
                )
            if rate_date > received_at.date():
                raise RuntimeError(
                    "Frankfurter returned a future-dated reference rate."
                )

            rates.append(
                ReferenceRate(
                    base=base,
                    quote=quote,
                    rate=rate,
                    rate_date=rate_date,
                    received_at=received_at,
                    provider_name=self.PROVIDER_NAME,
                    source_reference=(
                        f"{self.BASE_URL}/rates"
                        f"?base={base}&quotes={quote}"
                        f"&date={rate_date.isoformat()}"
                    ),
                )
            )

        return sorted(
            rates,
            key=lambda item: (
                item.base,
                item.quote,
                item.rate_date,
            ),
        )

    @staticmethod
    def _validate_currency(currency: str) -> str:
        normalized = currency.strip().upper()

        if len(normalized) != 3 or not normalized.isalpha():
            raise ValueError(
                "Currency must be a three-letter ISO currency code."
            )

        return normalized

    @classmethod
    def _validate_quotes(
        cls,
        quotes: list[str] | None,
        base: str,
    ) -> list[str]:
        if not quotes:
            return []

        normalized = sorted(
            {cls._validate_currency(quote) for quote in quotes}
        )

        if base in normalized:
            raise ValueError(
                "Quote currencies must differ from the base."
            )

        return normalized
