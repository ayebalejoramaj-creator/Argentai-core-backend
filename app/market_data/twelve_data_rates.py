"""Twelve Data real-time currency conversion observations.

These rates are trusted market references, not broker-executable conversion
prices. They are deliberately marked as unsuitable for final position-risk
sizing until a broker-specific conversion source is selected and verified.
"""

from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from typing import Any

import httpx

from app.risk.sizing import CurrencyConversionRate


class TwelveDataExchangeRateProvider:
    """Fetch timestamped FX conversion references from Twelve Data."""

    BASE_URL = "https://api.twelvedata.com"
    REQUEST_TIMEOUT = 15.0
    PROVIDER_NAME = "twelve_data"

    def __init__(
        self,
        api_key: str,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self.api_key = api_key.strip()
        self.client = client
        if not self.api_key:
            raise ValueError("Twelve Data API key cannot be empty.")

    async def fetch_rate(
        self,
        source_currency: str,
        target_currency: str,
    ) -> CurrencyConversionRate:
        source = self._validate_currency(source_currency)
        target = self._validate_currency(target_currency)
        if source == target:
            raise ValueError("Conversion currencies must be different.")

        symbol = f"{source}/{target}"
        params = {"symbol": symbol, "timezone": "UTC", "dp": "10"}
        headers = {"Authorization": f"apikey {self.api_key}"}

        if self.client is not None:
            response = await self.client.get(
                f"{self.BASE_URL}/exchange_rate",
                params=params,
                headers=headers,
                timeout=self.REQUEST_TIMEOUT,
            )
        else:
            async with httpx.AsyncClient(
                timeout=self.REQUEST_TIMEOUT,
            ) as client:
                response = await client.get(
                    f"{self.BASE_URL}/exchange_rate",
                    params=params,
                    headers=headers,
                )

        response.raise_for_status()
        payload: Any = response.json()
        if not isinstance(payload, dict):
            raise RuntimeError("Twelve Data returned an invalid exchange-rate response.")
        if payload.get("status") == "error":
            code = payload.get("code", "unknown")
            message = payload.get("message", "Unknown provider error.")
            raise RuntimeError(f"Twelve Data exchange-rate error {code}: {message}")

        try:
            returned_symbol = str(payload["symbol"]).replace(" ", "").upper()
            rate = Decimal(str(payload["rate"]))
            timestamp = int(payload["timestamp"])
            observed_at = datetime.fromtimestamp(timestamp, tz=UTC)
        except (KeyError, ValueError, TypeError, InvalidOperation, OverflowError) as exc:
            raise RuntimeError(
                "Twelve Data returned incomplete exchange-rate data."
            ) from exc

        if returned_symbol != symbol:
            raise RuntimeError("Twelve Data returned a different currency pair.")
        if not rate.is_finite() or rate <= 0 or timestamp <= 0:
            raise RuntimeError("Twelve Data returned an invalid exchange rate.")

        return CurrencyConversionRate(
            source_currency=source,
            target_currency=target,
            rate=rate,
            observed_at=observed_at,
            verified=True,
            source_name=self.PROVIDER_NAME,
            source_reference=(
                f"{self.BASE_URL}/exchange_rate?symbol={symbol}&timezone=UTC"
            ),
            risk_usable=False,
        )

    @staticmethod
    def _validate_currency(value: str) -> str:
        normalized = value.strip().upper()
        if len(normalized) != 3 or not normalized.isalpha():
            raise ValueError("Currency must be a three-letter currency code.")
        return normalized
