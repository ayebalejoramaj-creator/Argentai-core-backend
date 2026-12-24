"""Central, fail-closed risk assessment for proposed strategy signals.

This module only determines whether a proposal may be sent for human review.
It never approves, places, modifies, or closes an order.
"""

from decimal import ROUND_DOWN, Decimal
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.strategies.contracts import SignalDecision, StrategySignal


class RiskWarning(StrEnum):
    BELOW_MINIMUM_REWARD_RISK = "BELOW_MINIMUM_REWARD_RISK"


class RiskRejection(StrEnum):
    NO_TRADE = "NO_TRADE"
    INVALID_RISK_INPUT = "INVALID_RISK_INPUT"
    ACCOUNT_LEDGER_INCOMPLETE = "ACCOUNT_LEDGER_INCOMPLETE"
    DAILY_LOSS_LIMIT = "DAILY_LOSS_LIMIT"
    WEEKLY_LOSS_LIMIT = "WEEKLY_LOSS_LIMIT"
    MAX_OPEN_TRADES = "MAX_OPEN_TRADES"
    INSUFFICIENT_REWARD_RISK = "INSUFFICIENT_REWARD_RISK"
    UNVERIFIED_EVIDENCE = "UNVERIFIED_EVIDENCE"
    STALE_EVIDENCE = "STALE_EVIDENCE"
    RISK_BUDGET_EXCEEDED = "RISK_BUDGET_EXCEEDED"


class RiskPolicy(BaseModel):
    """Explicit account risk limits; no implicit capital assumptions."""

    model_config = ConfigDict(frozen=True)

    account_currency: str = Field(min_length=3, max_length=3)
    capital: Decimal = Field(gt=Decimal("0"))
    risk_per_trade: Decimal = Field(gt=Decimal("0"))
    daily_loss_limit: Decimal = Field(gt=Decimal("0"))
    weekly_loss_limit: Decimal = Field(gt=Decimal("0"))
    max_open_trades: int = Field(ge=1)
    minimum_reward_risk: Decimal = Field(gt=Decimal("0"))

    @model_validator(mode="after")
    def risk_limits_must_fit_capital(self) -> "RiskPolicy":
        if self.risk_per_trade > self.capital:
            raise ValueError("Per-trade risk cannot exceed account capital.")
        if self.daily_loss_limit > self.capital:
            raise ValueError("Daily loss limit cannot exceed account capital.")
        if self.weekly_loss_limit > self.capital:
            raise ValueError("Weekly loss limit cannot exceed account capital.")
        return self


class AccountRiskState(BaseModel):
    """Losses and reservations sourced from the account's authoritative ledger."""

    model_config = ConfigDict(frozen=True)

    daily_loss: Decimal = Field(default=Decimal("0"), ge=Decimal("0"))
    weekly_loss: Decimal = Field(default=Decimal("0"), ge=Decimal("0"))
    open_trades: int = Field(default=0, ge=0)
    pending_proposals: int = Field(default=0, ge=0)
    open_risk_reserved: Decimal = Field(default=Decimal("0"), ge=Decimal("0"))
    instrument_open_positions: dict[str, int] = Field(default_factory=dict)
    instrument_risk_reserved: dict[str, Decimal] = Field(default_factory=dict)
    ledger_complete: bool = True


class RiskAssessment(BaseModel):
    """Eligibility for review is not human approval or execution permission."""

    model_config = ConfigDict(frozen=True)

    eligible_for_human_review: bool
    rejection_reasons: tuple[RiskRejection, ...] = ()
    warnings: tuple[RiskWarning, ...] = ()
    risk_budget: Decimal = Field(ge=Decimal("0"))
    risk_per_unit: Decimal | None = Field(default=None, gt=Decimal("0"))
    position_size_units: Decimal | None = Field(default=None, ge=Decimal("0"))
    reward_risk_ratio: Decimal | None = Field(default=None, ge=Decimal("0"))


class CentralRiskManager:
    """Apply mandatory risk gates before any human approval can be requested."""

    def __init__(self, policy: RiskPolicy) -> None:
        self._policy = policy

    def assess(
        self,
        signal: StrategySignal,
        account_state: AccountRiskState,
        risk_per_unit: Decimal | None,
    ) -> RiskAssessment:
        """Assess a signal using loss-per-unit expressed in account currency."""
        reasons: list[RiskRejection] = []
        warnings: list[RiskWarning] = []

        if signal.decision == SignalDecision.NO_TRADE:
            return RiskAssessment(
                eligible_for_human_review=False,
                rejection_reasons=(RiskRejection.NO_TRADE,),
                risk_budget=Decimal("0"),
            )

        if not account_state.ledger_complete:
            reasons.append(RiskRejection.ACCOUNT_LEDGER_INCOMPLETE)

        if risk_per_unit is None or risk_per_unit <= 0:
            reasons.append(RiskRejection.INVALID_RISK_INPUT)

        if account_state.daily_loss >= self._policy.daily_loss_limit:
            reasons.append(RiskRejection.DAILY_LOSS_LIMIT)

        if account_state.weekly_loss >= self._policy.weekly_loss_limit:
            reasons.append(RiskRejection.WEEKLY_LOSS_LIMIT)

        if (
            account_state.open_trades + account_state.pending_proposals
        ) >= self._policy.max_open_trades:
            reasons.append(RiskRejection.MAX_OPEN_TRADES)

        if any(
            item.verification_status.value != "verified"
            for item in signal.evidence
        ):
            reasons.append(RiskRejection.UNVERIFIED_EVIDENCE)

        if any(not item.is_fresh for item in signal.evidence):
            reasons.append(RiskRejection.STALE_EVIDENCE)

        entry = signal.proposed_entry
        stop = signal.proposed_stop_loss
        target = signal.proposed_take_profit
        assert entry is not None and stop is not None and target is not None

        stop_distance = abs(entry - stop)
        reward_distance = abs(target - entry)
        reward_risk = reward_distance / stop_distance

        if reward_risk < self._policy.minimum_reward_risk:
            reasons.append(RiskRejection.INSUFFICIENT_REWARD_RISK)

        remaining_daily = (
            self._policy.daily_loss_limit
            - account_state.daily_loss
            - account_state.open_risk_reserved
        )
        remaining_weekly = (
            self._policy.weekly_loss_limit
            - account_state.weekly_loss
            - account_state.open_risk_reserved
        )
        risk_budget = max(
            min(
                self._policy.risk_per_trade,
                remaining_daily,
                remaining_weekly,
            ),
            Decimal("0"),
        )

        if risk_budget <= 0:
            reasons.append(RiskRejection.RISK_BUDGET_EXCEEDED)

        position_size: Decimal | None = None
        if risk_per_unit is not None and risk_per_unit > 0:
            position_size = (risk_budget / risk_per_unit).quantize(
                Decimal("0.00000001"),
                rounding=ROUND_DOWN,
            )
            if position_size <= 0:
                reasons.append(RiskRejection.RISK_BUDGET_EXCEEDED)

        return RiskAssessment(
            eligible_for_human_review=not reasons,
            rejection_reasons=tuple(dict.fromkeys(reasons)),
            warnings=tuple(dict.fromkeys(warnings)),
            risk_budget=risk_budget,
            risk_per_unit=(
                risk_per_unit if risk_per_unit is not None and risk_per_unit > 0 else None
            ),
            position_size_units=position_size,
            reward_risk_ratio=reward_risk,
        )
