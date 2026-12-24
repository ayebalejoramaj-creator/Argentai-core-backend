"""Compose persisted candle history and pairwise correlation measurement."""

from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal

from sqlalchemy.orm import Session

from app.market_data.history import load_candles_by_instrument
from app.risk.correlation import PairwiseCorrelation, calculate_pairwise_correlations


@dataclass(frozen=True)
class InstrumentHistoryQuality:
    """Descriptive history coverage; ages are reported without stale thresholds."""

    instrument: str
    candle_count: int
    first_observed_at: datetime | None
    latest_observed_at: datetime | None
    latest_received_at: datetime | None
    observation_age: timedelta | None
    receipt_age: timedelta | None


@dataclass(frozen=True)
class PersistedCorrelationReport:
    """Measurement output plus source and history-coverage metadata."""

    provider_name: str
    timeframe: str
    start: datetime
    end: datetime
    as_of: datetime
    minimum_observations: int
    history_quality: tuple[InstrumentHistoryQuality, ...]
    correlations: tuple[PairwiseCorrelation, ...]


def calculate_persisted_pairwise_correlations(
    session: Session,
    *,
    instruments: list[str],
    provider_name: str,
    timeframe: str,
    start: datetime,
    end: datetime,
    minimum_observations: int,
    as_of: datetime,
) -> PersistedCorrelationReport:
    """Measure correlations from one provider/timeframe's persisted candles.

    History coverage and observation/receipt ages are descriptive only. This
    function does not classify data as fresh or stale, infer source trust,
    impose concentration limits, or make a trade-eligibility decision.
    """
    if as_of.tzinfo is None or as_of.utcoffset() is None:
        raise ValueError("As-of timestamp must be timezone-aware.")
    if minimum_observations < 2:
        raise ValueError("Minimum observations must be at least two.")

    provider = provider_name.strip().lower()
    normalized_timeframe = timeframe.strip().lower()
    history = load_candles_by_instrument(
        session,
        instruments=instruments,
        provider_name=provider,
        timeframe=normalized_timeframe,
        start=start,
        end=end,
    )

    current = as_of
    quality = []
    for instrument, candles in history.items():
        if not candles:
            quality.append(
                InstrumentHistoryQuality(
                    instrument=instrument,
                    candle_count=0,
                    first_observed_at=None,
                    latest_observed_at=None,
                    latest_received_at=None,
                    observation_age=None,
                    receipt_age=None,
                )
            )
            continue

        observed_times = [candle.timestamp for candle in candles]
        received_times = [candle.received_at for candle in candles]
        if any(
            value.tzinfo is None or value.utcoffset() is None
            for value in (*observed_times, *received_times)
        ):
            raise ValueError("Persisted candle timestamps must be timezone-aware.")

        first_observed = min(observed_times)
        latest_observed = max(observed_times)
        latest_received = max(received_times)
        quality.append(
            InstrumentHistoryQuality(
                instrument=instrument,
                candle_count=len(candles),
                first_observed_at=first_observed,
                latest_observed_at=latest_observed,
                latest_received_at=latest_received,
                observation_age=current - latest_observed,
                receipt_age=current - latest_received,
            )
        )

    correlations = calculate_pairwise_correlations(
        history,
        provider_name=provider,
        timeframe=normalized_timeframe,
        minimum_observations=minimum_observations,
    )
    return PersistedCorrelationReport(
        provider_name=provider,
        timeframe=normalized_timeframe,
        start=start,
        end=end,
        as_of=current,
        minimum_observations=minimum_observations,
        history_quality=tuple(quality),
        correlations=correlations,
    )
