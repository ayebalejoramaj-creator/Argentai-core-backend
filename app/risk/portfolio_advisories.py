"""Build serializable, advisory-only correlation context for a proposal."""

from datetime import datetime

from sqlalchemy.orm import Session

from app.risk.correlation_warnings import (
    MINIMUM_ALIGNED_RETURNS,
    assess_correlation_advisory,
)
from app.risk.portfolio_correlation import calculate_persisted_pairwise_correlations


def build_portfolio_correlation_advisory(
    session: Session,
    *,
    candidate_instrument: str,
    open_instruments: list[str],
    provider_name: str,
    timeframe: str,
    start: datetime,
    end: datetime,
) -> dict:
    """Compare a candidate only with other instruments already in the ledger.

    Reads persisted candles only. Missing, insufficient, or uncalculable
    history is explicitly unavailable and never changes trade eligibility.
    """
    candidate = candidate_instrument.strip().upper()
    existing = sorted(
        {
            item.strip().upper()
            for item in open_instruments
            if item and item.strip() and item.strip().upper() != candidate
        }
    )
    if not existing:
        return {
            "status": "UNAVAILABLE",
            "reason": "NO_OTHER_OPEN_INSTRUMENTS",
            "minimum_aligned_returns": MINIMUM_ALIGNED_RETURNS,
            "comparisons": [],
            "history_quality": [],
            "advisory_only": True,
        }

    report = calculate_persisted_pairwise_correlations(
        session,
        instruments=[candidate, *existing],
        provider_name=provider_name,
        timeframe=timeframe,
        start=start,
        end=end,
        minimum_observations=MINIMUM_ALIGNED_RETURNS,
        as_of=end,
    )
    comparisons = []
    for result in report.correlations:
        if candidate not in {result.instrument_a, result.instrument_b}:
            continue
        advisory = assess_correlation_advisory(result)
        comparisons.append(
            {
                "instrument_a": advisory.instrument_a,
                "instrument_b": advisory.instrument_b,
                "level": advisory.level.value,
                "correlation": (
                    str(advisory.correlation)
                    if advisory.correlation is not None
                    else None
                ),
                "aligned_returns": advisory.aligned_returns,
                "minimum_aligned_returns": advisory.minimum_aligned_returns,
                "measurement_status": result.status,
                "message": advisory.message,
            }
        )

    history_quality = [
        {
            "instrument": item.instrument,
            "candle_count": item.candle_count,
            "first_observed_at": (
                item.first_observed_at.isoformat()
                if item.first_observed_at is not None
                else None
            ),
            "latest_observed_at": (
                item.latest_observed_at.isoformat()
                if item.latest_observed_at is not None
                else None
            ),
            "latest_received_at": (
                item.latest_received_at.isoformat()
                if item.latest_received_at is not None
                else None
            ),
            "observation_age_seconds": (
                item.observation_age.total_seconds()
                if item.observation_age is not None
                else None
            ),
            "receipt_age_seconds": (
                item.receipt_age.total_seconds()
                if item.receipt_age is not None
                else None
            ),
        }
        for item in report.history_quality
    ]
    available = any(item["level"] != "UNAVAILABLE" for item in comparisons)
    return {
        "status": "AVAILABLE" if available else "UNAVAILABLE",
        "reason": None if available else "INSUFFICIENT_OR_UNCALCULABLE_HISTORY",
        "provider": report.provider_name,
        "timeframe": report.timeframe,
        "window_start": report.start.isoformat(),
        "window_end": report.end.isoformat(),
        "as_of": report.as_of.isoformat(),
        "minimum_aligned_returns": report.minimum_observations,
        "comparisons": comparisons,
        "history_quality": history_quality,
        "advisory_only": True,
    }
