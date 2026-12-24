from datetime import UTC, datetime
from decimal import Decimal

import pytest

from app.goals.service import calculate_target_amount, evaluate_goal


def test_monthly_growth_target_calculates_from_opening_capital():
    assert calculate_target_amount(
        Decimal("500000"),
        Decimal("0.25"),
    ) == Decimal("125000.00000000")


def test_compounded_month_uses_actual_next_opening_capital():
    assert calculate_target_amount(
        Decimal("625000"),
        Decimal("0.25"),
    ) == Decimal("156250.00000000")


@pytest.mark.parametrize(
    ("opening_capital", "target_rate"),
    [
        (Decimal("0"), Decimal("0.25")),
        (Decimal("500000"), Decimal("0")),
        (Decimal("-1"), Decimal("0.25")),
        (Decimal("500000"), Decimal("-0.1")),
    ],
)
def test_growth_target_rejects_nonpositive_inputs(opening_capital, target_rate):
    with pytest.raises(ValueError):
        calculate_target_amount(opening_capital, target_rate)


def test_evaluation_separates_profit_target_from_deposits_and_withdrawals():
    result = evaluate_goal(
        opening_capital=Decimal("500000"),
        target_amount=Decimal("125000"),
        realized_pnl=Decimal("130000"),
        deposits=Decimal("20000"),
        profit_withdrawals=Decimal("30000"),
        capital_withdrawals=Decimal("10000"),
        period_start=datetime(2027, 1, 1, tzinfo=UTC),
        period_end=datetime(2027, 2, 1, tzinfo=UTC),
    )

    assert result.target_met is True
    assert result.retained_profit == Decimal("100000")
    assert result.closing_capital == Decimal("610000")


def test_deposits_do_not_count_as_trading_profit():
    result = evaluate_goal(
        opening_capital=Decimal("500000"),
        target_amount=Decimal("125000"),
        realized_pnl=Decimal("90000"),
        deposits=Decimal("100000"),
        period_start=datetime(2027, 1, 1, tzinfo=UTC),
        period_end=datetime(2027, 2, 1, tzinfo=UTC),
    )

    assert result.target_met is False
    assert result.closing_capital == Decimal("690000")


def test_withdrawals_are_removed_from_closing_capital():
    result = evaluate_goal(
        opening_capital=Decimal("500000"),
        target_amount=Decimal("125000"),
        realized_pnl=Decimal("125000"),
        profit_withdrawals=Decimal("50000"),
        period_start=datetime(2027, 1, 1, tzinfo=UTC),
        period_end=datetime(2027, 2, 1, tzinfo=UTC),
    )

    assert result.target_met is True
    assert result.retained_profit == Decimal("75000")
    assert result.closing_capital == Decimal("575000")


def test_evaluation_rejects_invalid_period_and_negative_closing_capital():
    start = datetime(2027, 1, 1, tzinfo=UTC)

    with pytest.raises(ValueError, match="Period end"):
        evaluate_goal(
            opening_capital=Decimal("500000"),
            target_amount=Decimal("125000"),
            realized_pnl=Decimal("0"),
            period_start=start,
            period_end=start,
        )

    with pytest.raises(ValueError, match="negative closing capital"):
        evaluate_goal(
            opening_capital=Decimal("500000"),
            target_amount=Decimal("125000"),
            realized_pnl=Decimal("-600000"),
            period_start=start,
            period_end=datetime(2027, 2, 1, tzinfo=UTC),
        )
