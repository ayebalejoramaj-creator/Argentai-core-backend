"""Shared, broker-neutral contract for Argentai strategy outputs.

Strategy engines may propose a trade, but this contract does not authorise
execution. Risk checks and explicit human approval remain separate gates.
"""

from datetime import UTC, datetime
from decimal import Decimal
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.intelligence.context import EvidenceStatus, EvidenceType


class StrategyHorizon(StrEnum):
    SHORT_TERM = "SHORT_TERM"
    INTRADAY = "INTRADAY"
    LONG_TERM = "LONG_TERM"


class SignalDecision(StrEnum):
    BUY = "BUY"
    SELL = "SELL"
    NO_TRADE = "NO_TRADE"


class EvidenceReference(BaseModel):
    """Minimal provenance and quality information for supporting evidence."""

    model_config = ConfigDict(frozen=True)

    evidence_type: EvidenceType
    source: str = Field(min_length=1, max_length=200)
    source_reference: str | None = Field(default=None, max_length=1000)
    observed_at: datetime
    verification_status: EvidenceStatus
    is_fresh: bool
    quality_score: Decimal = Field(ge=Decimal("0"), le=Decimal("1"))

    @field_validator("source")
    @classmethod
    def source_must_not_be_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Evidence source cannot be blank.")
        return value.strip()

    @field_validator("observed_at")
    @classmethod
    def observation_time_must_be_aware(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("Evidence timestamp must include a timezone.")
        return value.astimezone(UTC)


class StrategySignal(BaseModel):
    """A strategy proposal, never an executable order or approval."""

    model_config = ConfigDict(frozen=True)

    instrument: str = Field(min_length=1, max_length=50)
    timeframe: str = Field(min_length=1, max_length=20)
    horizon: StrategyHorizon
    strategy_name: str = Field(min_length=1, max_length=100)
    strategy_version: str = Field(min_length=1, max_length=50)
    decision: SignalDecision
    rationale: str = Field(min_length=1, max_length=5000)
    confidence: Decimal = Field(ge=Decimal("0"), le=Decimal("1"))
    generated_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    proposed_entry: Decimal | None = Field(default=None, gt=Decimal("0"))
    proposed_stop_loss: Decimal | None = Field(default=None, gt=Decimal("0"))
    proposed_take_profit: Decimal | None = Field(default=None, gt=Decimal("0"))
    evidence: tuple[EvidenceReference, ...] = ()

    @field_validator("instrument", "timeframe", "strategy_name", "strategy_version")
    @classmethod
    def required_text_must_not_be_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Required strategy fields cannot be blank.")
        return value.strip()

    @field_validator("generated_at")
    @classmethod
    def generation_time_must_be_aware(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("Signal timestamp must include a timezone.")
        return value.astimezone(UTC)

    @model_validator(mode="after")
    def validate_trade_proposal(self) -> "StrategySignal":
        prices = (
            self.proposed_entry,
            self.proposed_stop_loss,
            self.proposed_take_profit,
        )

        if self.decision == SignalDecision.NO_TRADE:
            if any(price is not None for price in prices):
                raise ValueError("NO_TRADE signals cannot contain trade prices.")
            return self

        if any(price is None for price in prices):
            raise ValueError(
                "BUY and SELL signals require entry, stop-loss and take-profit."
            )

        if not self.evidence:
            raise ValueError(
                "Directional signals require at least one evidence reference."
            )

        entry = self.proposed_entry
        stop = self.proposed_stop_loss
        target = self.proposed_take_profit

        if self.decision == SignalDecision.BUY and not stop < entry < target:
            raise ValueError(
                "BUY prices must satisfy stop-loss < entry < take-profit."
            )

        if self.decision == SignalDecision.SELL and not target < entry < stop:
            raise ValueError(
                "SELL prices must satisfy take-profit < entry < stop-loss."
            )

        return self
