"""Advisory-only interpretation policy for measured portfolio correlations.

These provisional thresholds produce informational warnings only. They never
reject a proposal, alter position sizing, or override the central risk policy.
"""

from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum

from app.risk.correlation import PairwiseCorrelation

MINIMUM_ALIGNED_RETURNS = 30
ELEVATED_POSITIVE_CORRELATION = Decimal("0.70")
STRONG_POSITIVE_CORRELATION = Decimal("0.85")


class CorrelationAdvisoryLevel(StrEnum):
    UNAVAILABLE = "UNAVAILABLE"
    NONE = "NONE"
    ELEVATED = "ELEVATED"
    STRONG = "STRONG"


@dataclass(frozen=True)
class CorrelationAdvisory:
    """Human-readable interpretation; never a trade eligibility decision."""

    instrument_a: str
    instrument_b: str
    level: CorrelationAdvisoryLevel
    correlation: Decimal | None
    aligned_returns: int
    minimum_aligned_returns: int
    message: str


def assess_correlation_advisory(
    result: PairwiseCorrelation,
    *,
    minimum_aligned_returns: int = MINIMUM_ALIGNED_RETURNS,
) -> CorrelationAdvisory:
    """Classify positive co-movement without making a risk-gate decision.

    Negative correlations do not trigger a positive-overlap warning. They are
    not described as safe or as a guaranteed hedge. Unavailable measurements
    remain unavailable rather than being interpreted as zero correlation.
    """
    if minimum_aligned_returns < 2:
        raise ValueError("Minimum aligned returns must be at least two.")
    if result.aligned_returns < 0:
        raise ValueError("Aligned return count cannot be negative.")

    if (
        result.status != "CALCULATED"
        or result.correlation is None
        or result.aligned_returns < minimum_aligned_returns
    ):
        return CorrelationAdvisory(
            instrument_a=result.instrument_a,
            instrument_b=result.instrument_b,
            level=CorrelationAdvisoryLevel.UNAVAILABLE,
            correlation=result.correlation,
            aligned_returns=result.aligned_returns,
            minimum_aligned_returns=minimum_aligned_returns,
            message=(
                "Correlation warning unavailable: the aligned historical "
                "return sample is insufficient or the measurement could "
                "not be calculated. This is not evidence of low portfolio risk."
            ),
        )

    if not Decimal("-1") <= result.correlation <= Decimal("1"):
        raise ValueError("Correlation must be between -1 and 1.")

    if result.correlation >= STRONG_POSITIVE_CORRELATION:
        level = CorrelationAdvisoryLevel.STRONG
        message = (
            "Strong positive historical co-movement detected. These "
            "instruments may create overlapping exposure; review combined "
            "portfolio risk before approving."
        )
    elif result.correlation >= ELEVATED_POSITIVE_CORRELATION:
        level = CorrelationAdvisoryLevel.ELEVATED
        message = (
            "Elevated positive historical co-movement detected. Consider "
            "whether these positions add overlapping portfolio exposure."
        )
    else:
        level = CorrelationAdvisoryLevel.NONE
        message = (
            "No elevated positive-correlation warning at the provisional "
            "thresholds. This does not establish that the positions are safe "
            "or independent."
        )

    return CorrelationAdvisory(
        instrument_a=result.instrument_a,
        instrument_b=result.instrument_b,
        level=level,
        correlation=result.correlation,
        aligned_returns=result.aligned_returns,
        minimum_aligned_returns=minimum_aligned_returns,
        message=message,
    )
