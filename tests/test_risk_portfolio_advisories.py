from datetime import UTC, datetime, timedelta
from decimal import Decimal
from types import SimpleNamespace

from app.risk.correlation import PairwiseCorrelation
from app.risk.portfolio_advisories import build_portfolio_correlation_advisory


def test_no_other_open_instruments_is_explicitly_unavailable():
    result = build_portfolio_correlation_advisory(
        None,
        candidate_instrument="EURUSD",
        open_instruments=["EURUSD"],
        provider_name="test-provider",
        timeframe="1h",
        start=datetime(2026, 1, 1, tzinfo=UTC),
        end=datetime(2026, 1, 2, tzinfo=UTC),
    )
    assert result["status"] == "UNAVAILABLE"
    assert result["reason"] == "NO_OTHER_OPEN_INSTRUMENTS"
    assert result["comparisons"] == []
    assert result["advisory_only"] is True


def test_persisted_positive_correlation_is_exposed_as_advisory_only(monkeypatch):
    now = datetime(2026, 1, 2, tzinfo=UTC)
    correlation = PairwiseCorrelation(
        instrument_a="EURUSD",
        instrument_b="GBPUSD",
        correlation=Decimal("0.88"),
        aligned_returns=42,
        status="CALCULATED",
    )
    quality = SimpleNamespace(
        instrument="EURUSD",
        candle_count=43,
        first_observed_at=now - timedelta(days=2),
        latest_observed_at=now - timedelta(hours=1),
        latest_received_at=now - timedelta(minutes=55),
        observation_age=timedelta(hours=1),
        receipt_age=timedelta(minutes=55),
    )
    monkeypatch.setattr(
        "app.risk.portfolio_advisories.calculate_persisted_pairwise_correlations",
        lambda *args, **kwargs: SimpleNamespace(
            provider_name="test-provider",
            timeframe="1h",
            start=now - timedelta(days=2),
            end=now,
            as_of=now,
            minimum_observations=30,
            history_quality=(quality,),
            correlations=(correlation,),
        ),
    )

    result = build_portfolio_correlation_advisory(
        object(),
        candidate_instrument="EURUSD",
        open_instruments=["GBPUSD", "EURUSD"],
        provider_name="test-provider",
        timeframe="1h",
        start=now - timedelta(days=2),
        end=now,
    )

    assert result["status"] == "AVAILABLE"
    assert result["advisory_only"] is True
    assert result["comparisons"][0]["level"] == "STRONG"
    assert result["comparisons"][0]["correlation"] == "0.88"
    assert result["comparisons"][0]["aligned_returns"] == 42
    assert result["history_quality"][0]["instrument"] == "EURUSD"
    assert result["history_quality"][0]["receipt_age_seconds"] == 3300
