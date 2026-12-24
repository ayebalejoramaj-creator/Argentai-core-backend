"""Deterministic calculations for growth goals and capital evaluations."""

from dataclasses import dataclass
from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal

MONEY_QUANTUM = Decimal("0.00000001")


@dataclass(frozen=True)
class GoalEvaluationResult:
    opening_capital: Decimal
    target_amount: Decimal
    realized_pnl: Decimal
    deposits: Decimal
    profit_withdrawals: Decimal
    capital_withdrawals: Decimal
    retained_profit: Decimal
    closing_capital: Decimal
    target_met: bool


def calculate_target_amount(
    opening_capital: Decimal,
    target_rate: Decimal,
) -> Decimal:
    """Calculate the monetary profit target from opening capital and rate."""

    if opening_capital <= 0:
        raise ValueError("Opening capital must be greater than zero.")
    if target_rate <= 0:
        raise ValueError("Target rate must be greater than zero.")

    return (opening_capital * target_rate).quantize(
        MONEY_QUANTUM,
        rounding=ROUND_HALF_UP,
    )


def evaluate_goal(
    *,
    opening_capital: Decimal,
    target_amount: Decimal,
    realized_pnl: Decimal,
    deposits: Decimal = Decimal("0"),
    profit_withdrawals: Decimal = Decimal("0"),
    capital_withdrawals: Decimal = Decimal("0"),
    period_start: datetime,
    period_end: datetime,
) -> GoalEvaluationResult:
    """Evaluate trading profit separately from deposits and withdrawals."""

    if opening_capital < 0:
        raise ValueError("Opening capital cannot be negative.")
    if target_amount <= 0:
        raise ValueError("Target amount must be greater than zero.")
    if deposits < 0 or profit_withdrawals < 0 or capital_withdrawals < 0:
        raise ValueError("Deposits and withdrawals cannot be negative.")
    if period_end <= period_start:
        raise ValueError("Period end must be later than period start.")

    closing_capital = (
        opening_capital
        + realized_pnl
        + deposits
        - profit_withdrawals
        - capital_withdrawals
    )
    if closing_capital < 0:
        raise ValueError("The evaluated movements produce negative closing capital.")

    retained_profit = realized_pnl - profit_withdrawals

    return GoalEvaluationResult(
        opening_capital=opening_capital,
        target_amount=target_amount,
        realized_pnl=realized_pnl,
        deposits=deposits,
        profit_withdrawals=profit_withdrawals,
        capital_withdrawals=capital_withdrawals,
        retained_profit=retained_profit,
        closing_capital=closing_capital,
        target_met=realized_pnl >= target_amount,
    )
