"""Pairwise portfolio correlation from synchronized, same-source candle returns.

This module measures correlation only. It does not impose a concentration limit,
classify a portfolio as safe, or make a trade-eligibility decision.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import timedelta
from decimal import Decimal, localcontext

from app.market_data.providers import MarketCandle

TIMEFRAME_INTERVALS = {
    "1m": timedelta(minutes=1),
    "5m": timedelta(minutes=5),
    "15m": timedelta(minutes=15),
    "30m": timedelta(minutes=30),
    "1h": timedelta(hours=1),
    "4h": timedelta(hours=4),
    "1d": timedelta(days=1),
    "1w": timedelta(weeks=1),
}


@dataclass(frozen=True)
class PairwiseCorrelation:
    """Correlation result for one pair of instruments."""

    instrument_a: str
    instrument_b: str
    correlation: Decimal | None
    aligned_returns: int
    status: str


def calculate_pairwise_correlations(
    candles_by_instrument: Mapping[str, Sequence[MarketCandle]],
    *,
    provider_name: str,
    timeframe: str,
    minimum_observations: int,
) -> tuple[PairwiseCorrelation, ...]:
    """Calculate Pearson correlation of synchronized log returns.

    Only exact adjacent timeframe intervals are included. Missing candles are
    skipped rather than bridged. A single provider and timeframe are required
    so source/timeframe differences are not silently mixed. The caller must
    supply its minimum sample requirement explicitly; no policy default exists.
    """
    provider = provider_name.strip().lower()
    interval = TIMEFRAME_INTERVALS.get(timeframe.strip().lower())
    if not provider:
        raise ValueError("Provider name cannot be blank.")
    if interval is None:
        raise ValueError("Unsupported fixed-duration correlation timeframe.")
    if minimum_observations < 2:
        raise ValueError("Minimum observations must be at least two.")

    normalized: dict[str, dict] = {}
    for raw_instrument, candles in candles_by_instrument.items():
        instrument = raw_instrument.strip().upper()
        if not instrument:
            raise ValueError("Instrument names cannot be blank.")
        if instrument in normalized:
            raise ValueError("Instrument names must be unique after normalization.")

        closes = {}
        for candle in candles:
            if candle.instrument.strip().upper() != instrument:
                raise ValueError("Candle instrument does not match its mapping key.")
            if candle.timeframe.strip().lower() != timeframe.strip().lower():
                raise ValueError("All candles must use the requested timeframe.")
            if (candle.provider_name or "").strip().lower() != provider:
                raise ValueError("All candles must come from the requested provider.")
            if candle.timestamp.tzinfo is None or candle.timestamp.utcoffset() is None:
                raise ValueError("Candle timestamps must be timezone-aware.")
            if candle.close <= 0:
                raise ValueError("Candle close prices must be positive.")
            timestamp = candle.timestamp
            if timestamp in closes:
                raise ValueError("Duplicate candle timestamp for an instrument.")
            closes[timestamp] = Decimal(candle.close)

        normalized[instrument] = closes

    results = []
    instruments = sorted(normalized)
    for index, instrument_a in enumerate(instruments):
        for instrument_b in instruments[index + 1:]:
            closes_a = normalized[instrument_a]
            closes_b = normalized[instrument_b]
            shared_times = sorted(set(closes_a).intersection(closes_b))
            returns_a = []
            returns_b = []

            for previous, current in zip(shared_times, shared_times[1:]):
                if current - previous != interval:
                    continue
                returns_a.append((closes_a[current] / closes_a[previous]).ln())
                returns_b.append((closes_b[current] / closes_b[previous]).ln())

            count = len(returns_a)
            if count < minimum_observations:
                results.append(
                    PairwiseCorrelation(
                        instrument_a=instrument_a,
                        instrument_b=instrument_b,
                        correlation=None,
                        aligned_returns=count,
                        status="INSUFFICIENT_ALIGNED_RETURNS",
                    )
                )
                continue

            with localcontext() as context:
                context.prec = 28
                mean_a = sum(returns_a, Decimal("0")) / count
                mean_b = sum(returns_b, Decimal("0")) / count
                centered_a = [value - mean_a for value in returns_a]
                centered_b = [value - mean_b for value in returns_b]
                sum_a = sum((value * value for value in centered_a), Decimal("0"))
                sum_b = sum((value * value for value in centered_b), Decimal("0"))
                if sum_a == 0 or sum_b == 0:
                    correlation = None
                    status = "ZERO_VARIANCE"
                else:
                    covariance = sum(
                        (a * b for a, b in zip(centered_a, centered_b)),
                        Decimal("0"),
                    )
                    correlation = covariance / (sum_a * sum_b).sqrt()
                    correlation = max(
                        Decimal("-1"),
                        min(Decimal("1"), correlation),
                    )
                    status = "CALCULATED"

            results.append(
                PairwiseCorrelation(
                    instrument_a=instrument_a,
                    instrument_b=instrument_b,
                    correlation=correlation,
                    aligned_returns=count,
                    status=status,
                )
            )

    return tuple(results)
