"""Instrument-aware, fail-closed account-currency risk sizing.

One position unit is defined by each InstrumentSpecification. For FX, it is
commonly one lot, whose contract_size is the number of base-currency units.
No instrument defaults or exchange rates are inferred by this module.
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from app.strategies.contracts import SignalDecision, StrategySignal


def _normalise_currency(value: str, field_name: str) -> str:
    """Validate and normalize an ISO-style three-letter currency code."""
    normalized = value.strip().upper()
    if len(normalized) != 3 or not normalized.isalpha():
        raise ValueError(f"{field_name} must be a three-letter currency code.")
    return normalized


@dataclass(frozen=True)
class InstrumentSpecification:
    """Verified contract facts supplied by a broker or instrument authority."""

    instrument: str
    quote_currency: str
    contract_size: Decimal
    price_increment: Decimal
    position_unit: str
    verified: bool
    source_name: str | None = None
    source_reference: str | None = None
    verified_at: datetime | None = None

    def __post_init__(self) -> None:
        instrument = self.instrument.strip().upper()
        if not instrument:
            raise ValueError("Instrument cannot be blank.")
        object.__setattr__(self, "instrument", instrument)
        object.__setattr__(
            self,
            "quote_currency",
            _normalise_currency(self.quote_currency, "Quote currency"),
        )
        if (
            not self.contract_size.is_finite()
            or not self.price_increment.is_finite()
            or self.contract_size <= 0
            or self.price_increment <= 0
        ):
            raise ValueError("Contract size and price increment must be finite and positive.")
        if not self.position_unit.strip():
            raise ValueError("Position unit must be explicit.")
        object.__setattr__(self, "position_unit", self.position_unit.strip())
        if self.verified and not (
            self.source_name
            and self.source_name.strip()
            and self.source_reference
            and self.source_reference.strip()
            and self.verified_at is not None
            and self.verified_at.tzinfo is not None
            and self.verified_at.utcoffset() is not None
        ):
            raise ValueError(
                "Verified instrument specifications require source provenance "
                "and verification time."
            )


@dataclass(frozen=True)
class CurrencyConversionRate:
    """A directed conversion rate: one unit of source equals rate target units."""

    source_currency: str
    target_currency: str
    rate: Decimal
    observed_at: datetime
    verified: bool
    source_name: str | None = None
    source_reference: str | None = None
    risk_usable: bool = False

    def __post_init__(self) -> None:
        source = _normalise_currency(self.source_currency, "Source currency")
        target = _normalise_currency(self.target_currency, "Target currency")
        object.__setattr__(self, "source_currency", source)
        object.__setattr__(self, "target_currency", target)
        if source == target:
            raise ValueError("Conversion currencies must be different.")
        if not self.rate.is_finite() or self.rate <= 0:
            raise ValueError("Conversion rate must be finite and positive.")
        if self.observed_at.tzinfo is None or self.observed_at.utcoffset() is None:
            raise ValueError("Conversion timestamp must be timezone-aware.")
        if self.verified and not (
            self.source_name
            and self.source_name.strip()
            and self.source_reference
            and self.source_reference.strip()
        ):
            raise ValueError(
                "Verified conversion rates require source provenance."
            )


class RiskPerUnitCalculationError(ValueError):
    """Raised when a trustworthy account-currency loss cannot be calculated."""


class AccountCurrencyRiskCalculator:
    """Resolve stop-loss risk for one explicitly defined position unit."""

    def __init__(
        self,
        *,
        account_currency: str,
        specifications: tuple[InstrumentSpecification, ...],
        conversion_rates: tuple[CurrencyConversionRate, ...] = (),
        maximum_rate_age: timedelta = timedelta(minutes=15),
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self._account_currency = _normalise_currency(
            account_currency, "Account currency"
        )
        if maximum_rate_age <= timedelta(0):
            raise ValueError("Maximum conversion-rate age must be positive.")
        self._specifications = {
            item.instrument: item for item in specifications
        }
        if len(self._specifications) != len(specifications):
            raise ValueError("Instrument specifications must be unique.")
        self._rates = tuple(conversion_rates)
        self._maximum_rate_age = maximum_rate_age
        self._clock = clock or (lambda: datetime.now(UTC))

    def resolve(self, signal: StrategySignal) -> Decimal:
        """Return loss for one position unit in account currency."""
        if signal.decision == SignalDecision.NO_TRADE:
            raise RiskPerUnitCalculationError("NO_TRADE signals have no position risk.")

        instrument = signal.instrument.strip().upper()
        specification = self._specifications.get(instrument)
        if specification is None:
            raise RiskPerUnitCalculationError(
                f"No instrument specification is registered for {instrument}."
            )
        if not specification.verified:
            raise RiskPerUnitCalculationError(
                f"Instrument specification for {instrument} is not verified."
            )

        entry = signal.proposed_entry
        stop = signal.proposed_stop_loss
        if entry is None or stop is None:
            raise RiskPerUnitCalculationError("Entry and stop-loss prices are required.")

        stop_distance = abs(entry - stop)
        if not stop_distance.is_finite() or stop_distance <= 0:
            raise RiskPerUnitCalculationError("Stop-loss distance must be finite and positive.")

        # The contract multiplier states the quote-currency value of a 1.0
        # price move for one position unit. For FX this is base units per lot.
        quote_currency_loss = stop_distance * specification.contract_size
        conversion = self._conversion_rate(specification.quote_currency)
        result = quote_currency_loss * conversion
        if not result.is_finite() or result <= 0:
            raise RiskPerUnitCalculationError(
                "Calculated account-currency risk is not finite and positive."
            )
        return result

    def _conversion_rate(self, source_currency: str) -> Decimal:
        if source_currency == self._account_currency:
            return Decimal("1")

        now = self._clock()
        if now.tzinfo is None or now.utcoffset() is None:
            raise RiskPerUnitCalculationError("Calculator clock must be timezone-aware.")

        for item in self._rates:
            age = now - item.observed_at
            if age < timedelta(0) or age > self._maximum_rate_age:
                continue
            if not item.verified or not item.risk_usable:
                continue
            if (
                item.source_currency == source_currency
                and item.target_currency == self._account_currency
            ):
                return item.rate
            if (
                item.source_currency == self._account_currency
                and item.target_currency == source_currency
            ):
                return Decimal("1") / item.rate

        raise RiskPerUnitCalculationError(
            f"No fresh, verified conversion rate from {source_currency} "
            f"to {self._account_currency} is available."
        )
