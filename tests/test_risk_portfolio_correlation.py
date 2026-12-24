from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from app.market_data.providers import MarketCandle
from app.risk.portfolio_correlation import (
    calculate_persisted_pairwise_correlations,
)


def make_candles(instrument, closes, *, received_offset=timedelta(minutes=1)):
    start = datetime(2026, 12, 24, 10, tzinfo=UTC)
    return [
        MarketCandle(
            instrument=instrument,
            timeframe="1h",
            timestamp=start + timedelta(hours=index),
            open=Decimal(str(close)),
            high=Decimal(str(close)),
            low=Decimal(str(close)),
            close=Decimal(str(close)),
            received_at=start + timedelta(hours=index) + received_offset,
            provider_name="feed_a",
        )
        for index, close in enumerate(closes)
    ]


def test_reports_persisted_pairwise_correlation_and_history_ages(monkeypatch):
    import app.risk.portfolio_correlation as module

    history = {
        "EURUSD": make_candles("EURUSD", [100, 110, 99, 108.9]),
        "GBPUSD": make_candles("GBPUSD", [200, 220, 198, 217.8]),
        "USDJPY": [],
    }
    captured = {}

    def fake_loader(session, **kwargs):
        captured.update(kwargs)
        return history

    monkeypatch.setattr(module, "load_candles_by_instrument", fake_loader)
    as_of = datetime(2026, 12, 24, 14, tzinfo=UTC)

    report = calculate_persisted_pairwise_correlations(
        object(),
        instruments=["EURUSD", "GBPUSD", "USDJPY"],
        provider_name=" FEED_A ",
        timeframe="1H",
        start=datetime(2026, 12, 24, 9, tzinfo=UTC),
        end=datetime(2026, 12, 24, 14, tzinfo=UTC),
        minimum_observations=3,
        as_of=as_of,
    )

    assert captured["provider_name"] == "feed_a"
    assert captured["timeframe"] == "1h"
    assert report.provider_name == "feed_a"
    assert report.timeframe == "1h"
    assert len(report.correlations) == 3
    eur_gbp = next(
        item for item in report.correlations
        if (item.instrument_a, item.instrument_b) == ("EURUSD", "GBPUSD")
    )
    assert eur_gbp.status == "CALCULATED"
    assert eur_gbp.aligned_returns == 3
    assert eur_gbp.correlation == Decimal("1")

    eur_quality = report.history_quality[0]
    assert eur_quality.instrument == "EURUSD"
    assert eur_quality.candle_count == 4
    assert eur_quality.latest_observed_at == datetime(
        2026, 12, 24, 13, tzinfo=UTC
    )
    assert eur_quality.latest_received_at == datetime(
        2026, 12, 24, 13, 1, tzinfo=UTC
    )
    assert eur_quality.observation_age == timedelta(hours=1)
    assert eur_quality.receipt_age == timedelta(minutes=59)

    empty_quality = report.history_quality[2]
    assert empty_quality.instrument == "USDJPY"
    assert empty_quality.candle_count == 0
    assert empty_quality.observation_age is None
    assert empty_quality.receipt_age is None


def test_rejects_naive_as_of_before_loading_history(monkeypatch):
    import app.risk.portfolio_correlation as module

    def unexpected_loader(*args, **kwargs):
        pytest.fail("History must not be queried for an invalid as-of timestamp.")

    monkeypatch.setattr(module, "load_candles_by_instrument", unexpected_loader)
    with pytest.raises(ValueError, match="As-of timestamp"):
        calculate_persisted_pairwise_correlations(
            object(),
            instruments=["EURUSD"],
            provider_name="feed_a",
            timeframe="1h",
            start=datetime(2026, 12, 24, 9, tzinfo=UTC),
            end=datetime(2026, 12, 24, 14, tzinfo=UTC),
            minimum_observations=3,
            as_of=datetime(2026, 12, 24, 14),
        )


def test_rejects_implicit_or_invalid_minimum_observations(monkeypatch):
    import app.risk.portfolio_correlation as module

    def unexpected_loader(*args, **kwargs):
        pytest.fail("History must not be queried for an invalid sample policy.")

    monkeypatch.setattr(module, "load_candles_by_instrument", unexpected_loader)
    with pytest.raises(ValueError, match="at least two"):
        calculate_persisted_pairwise_correlations(
            object(),
            instruments=["EURUSD"],
            provider_name="feed_a",
            timeframe="1h",
            start=datetime(2026, 12, 24, 9, tzinfo=UTC),
            end=datetime(2026, 12, 24, 14, tzinfo=UTC),
            minimum_observations=1,
            as_of=datetime(2026, 12, 24, 14, tzinfo=UTC),
        )
