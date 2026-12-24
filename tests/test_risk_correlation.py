from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from app.market_data.providers import MarketCandle
from app.risk.correlation import calculate_pairwise_correlations


def make_candles(instrument, closes, *, provider="feed", timeframe="1h"):
    start = datetime(2026, 12, 1, tzinfo=UTC)
    return [
        MarketCandle(
            instrument=instrument,
            timeframe=timeframe,
            timestamp=start + timedelta(hours=index),
            open=Decimal(str(close)),
            high=Decimal(str(close)),
            low=Decimal(str(close)),
            close=Decimal(str(close)),
            provider_name=provider,
        )
        for index, close in enumerate(closes)
    ]


def test_calculates_positive_correlation_from_aligned_log_returns():
    result = calculate_pairwise_correlations(
        {
            "EURUSD": make_candles("EURUSD", [100, 110, 99, 108.9]),
            "GBPUSD": make_candles("GBPUSD", [200, 220, 198, 217.8]),
        },
        provider_name="feed",
        timeframe="1h",
        minimum_observations=3,
    )

    assert len(result) == 1
    assert result[0].status == "CALCULATED"
    assert result[0].aligned_returns == 3
    assert result[0].correlation == Decimal("1")


def test_calculates_inverse_correlation():
    result = calculate_pairwise_correlations(
        {
            "A": make_candles("A", [100, 110, 100, 110]),
            "B": make_candles("B", [100, 100 / 1.1, 100, 100 / 1.1]),
        },
        provider_name="feed",
        timeframe="1h",
        minimum_observations=3,
    )

    assert result[0].status == "CALCULATED"
    assert result[0].correlation is not None
    assert abs(result[0].correlation - Decimal("-1")) < Decimal("1e-24")


def test_does_not_bridge_missing_time_intervals():
    candles_a = make_candles("A", [100, 110, 120, 130])
    candles_b = make_candles("B", [100, 110, 120, 130])
    candles_b = [candles_b[0], candles_b[2], candles_b[3]]

    result = calculate_pairwise_correlations(
        {"A": candles_a, "B": candles_b},
        provider_name="feed",
        timeframe="1h",
        minimum_observations=2,
    )

    assert result[0].aligned_returns == 1
    assert result[0].correlation is None
    assert result[0].status == "INSUFFICIENT_ALIGNED_RETURNS"


def test_rejects_mixed_provider_or_timeframe():
    with pytest.raises(ValueError, match="requested provider"):
        calculate_pairwise_correlations(
            {
                "A": make_candles("A", [100, 101]),
                "B": make_candles("B", [100, 101], provider="other"),
            },
            provider_name="feed",
            timeframe="1h",
            minimum_observations=2,
        )


def test_reports_zero_variance_without_fabricating_correlation():
    result = calculate_pairwise_correlations(
        {
            "A": make_candles("A", [100, 100, 100]),
            "B": make_candles("B", [100, 101, 102]),
        },
        provider_name="feed",
        timeframe="1h",
        minimum_observations=2,
    )

    assert result[0].correlation is None
    assert result[0].status == "ZERO_VARIANCE"


def test_rejects_unsupported_monthly_interval_and_implicit_sample_policy():
    candles = {
        "A": make_candles("A", [100, 101]),
        "B": make_candles("B", [100, 101]),
    }
    with pytest.raises(ValueError, match="Unsupported"):
        calculate_pairwise_correlations(
            candles,
            provider_name="feed",
            timeframe="1mo",
            minimum_observations=2,
        )
    with pytest.raises(ValueError, match="at least two"):
        calculate_pairwise_correlations(
            candles,
            provider_name="feed",
            timeframe="1h",
            minimum_observations=1,
        )
