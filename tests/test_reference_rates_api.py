
from datetime import date, datetime, timezone
from decimal import Decimal
from types import SimpleNamespace

from fastapi.testclient import TestClient

from app.main import app


class FakeReferenceRateProvider:
    async def fetch_latest_rates(self, base, quotes):
        if base != "EUR":
            raise ValueError("Invalid base currency.")

        if quotes and "EUR" in quotes:
            raise ValueError("Quote currencies must differ from the base.")

        return [
            SimpleNamespace(
                base="EUR",
                quote="USD",
                rate=Decimal("1.0805"),
                rate_date=date(2026, 12, 14),
                received_at=datetime(
                    2026, 12, 14, 11, 55, tzinfo=timezone.utc
                ),
                provider_name="frankfurter",
                source_reference=(
                    "https://api.frankfurter.dev/v2/rates"
                    "?base=EUR&quotes=USD&date=2026-12-14"
                ),
            )
        ]


def test_reference_rates_endpoint_returns_reference_data(monkeypatch):
    monkeypatch.setattr(
        "app.main.create_reference_rate_provider",
        FakeReferenceRateProvider,
    )

    with TestClient(app) as client:
        response = client.get(
            "/api/v1/market-data/reference-rates",
            params={"base": "EUR", "quotes": "USD,UGX"},
        )

    assert response.status_code == 200

    payload = response.json()

    assert payload["status"] == "success"
    assert payload["provider"] == "frankfurter"
    assert payload["data_classification"] == (
        "DAILY_REFERENCE_RATE_NOT_EXECUTABLE_PRICE"
    )
    assert payload["base"] == "EUR"
    assert payload["count"] == 1

    rate = payload["rates"][0]

    assert rate["base"] == "EUR"
    assert rate["quote"] == "USD"
    assert rate["rate"] == "1.0805"
    assert rate["rate_date"] == "2026-12-14"
    assert rate["provider"] == "frankfurter"
    assert "frankfurter.dev" in rate["source_reference"]


def test_reference_rates_endpoint_rejects_invalid_currency(monkeypatch):
    monkeypatch.setattr(
        "app.main.create_reference_rate_provider",
        FakeReferenceRateProvider,
    )

    with TestClient(app) as client:
        response = client.get(
            "/api/v1/market-data/reference-rates",
            params={"base": "EUR", "quotes": "EUR"},
        )

    assert response.status_code == 422
    assert "differ" in response.json()["detail"]


def test_reference_rates_endpoint_handles_unavailable_provider(monkeypatch):
    monkeypatch.setattr(
        "app.main.create_reference_rate_provider",
        FakeReferenceRateProvider,
    )

    with TestClient(app) as client:
        app.state.reference_rate_provider = None

        response = client.get(
            "/api/v1/market-data/reference-rates"
        )

    assert response.status_code == 503
