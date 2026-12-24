from decimal import Decimal

import pytest

from app.risk.correlation import PairwiseCorrelation
from app.risk.correlation_warnings import (
    MINIMUM_ALIGNED_RETURNS,
    CorrelationAdvisoryLevel,
    assess_correlation_advisory,
)


def pair(correlation, *, count=MINIMUM_ALIGNED_RETURNS, status="CALCULATED"):
    return PairwiseCorrelation(
        instrument_a="EURUSD",
        instrument_b="GBPUSD",
        correlation=Decimal(correlation) if correlation is not None else None,
        aligned_returns=count,
        status=status,
    )


def test_strong_positive_correlation_produces_strong_advisory():
    result = assess_correlation_advisory(pair("0.85"))
    assert result.level == CorrelationAdvisoryLevel.STRONG
    assert result.correlation == Decimal("0.85")
    assert result.minimum_aligned_returns == 30
    assert "overlapping exposure" in result.message


def test_elevated_positive_correlation_produces_elevated_advisory():
    result = assess_correlation_advisory(pair("0.70"))
    assert result.level == CorrelationAdvisoryLevel.ELEVATED


def test_correlation_below_elevated_threshold_has_no_warning():
    result = assess_correlation_advisory(pair("0.69"))
    assert result.level == CorrelationAdvisoryLevel.NONE


@pytest.mark.parametrize("value", ["-1", "-0.85", "-0.70", "0"])
def test_negative_or_zero_correlation_does_not_trigger_positive_overlap_warning(value):
    result = assess_correlation_advisory(pair(value))
    assert result.level == CorrelationAdvisoryLevel.NONE
    assert "does not establish" in result.message


def test_insufficient_sample_is_unavailable_not_zero_correlation():
    result = assess_correlation_advisory(pair("0.99", count=29))
    assert result.level == CorrelationAdvisoryLevel.UNAVAILABLE
    assert result.correlation == Decimal("0.99")
    assert "not evidence of low portfolio risk" in result.message


def test_uncalculable_measurement_is_unavailable():
    result = assess_correlation_advisory(
        pair(None, count=30, status="ZERO_VARIANCE")
    )
    assert result.level == CorrelationAdvisoryLevel.UNAVAILABLE
    assert result.correlation is None


def test_minimum_sample_requirement_is_explicit_and_configurable():
    result = assess_correlation_advisory(
        pair("0.90", count=20),
        minimum_aligned_returns=20,
    )
    assert result.level == CorrelationAdvisoryLevel.STRONG
    assert result.minimum_aligned_returns == 20


def test_invalid_minimum_sample_is_rejected():
    with pytest.raises(ValueError, match="at least two"):
        assess_correlation_advisory(pair("0.90"), minimum_aligned_returns=1)


def test_out_of_range_correlation_is_rejected():
    with pytest.raises(ValueError, match="between -1 and 1"):
        assess_correlation_advisory(pair("1.01"))


def test_negative_sample_count_is_rejected():
    with pytest.raises(ValueError, match="cannot be negative"):
        assess_correlation_advisory(pair("0.90", count=-1))
