"""Instrument-aware, fail-closed account-currency risk sizing.

One position unit is defined by each InstrumentSpecification. For FX, it is
commonly one lot, whose contract_size is the number of base-currency units.
No instrument defaults or exchange rates are inferred by this module.
"""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from collections.abc import Callable

from app.strategies.contracts import SignalDecision, StrategySignal


@dataclass(frozen=True)
class InstrumentSpecification:
    """Verified contract facts supplied by a broker or instrument authority."""

    instrument: str
    quote_currency: str
    contract_size: Decimal
    price_increment: Decimal
    position_unit: str
    verified: bool

    def __post_init__(self) -> None:
        if not self.instrument.strip():
            raise ValueError("Instrument cannot be blank.")
        if len(self.quote_currency) != 3:
            raise ValueError("Quote currency must be a three-letter code.")
        if self.contract_size <= 0 or self.price_increment <= 0:
            raise ValueError("Contract size and price increment must be positive.")
        if not self.position_unit.strip():
            raise ValueError("Position unit must be explicit.")


@dataclass(frozen=True)
class CurrencyConversionRate:
    """A directed conversion rate: one unit of source equals rate target units."""

    source_currency: str
    target_currency: str
    rate: Decimal
    observed_at: datetime
    verified: bool

    def __post_init__(self) -> None:
        if len(self.source_currency) != 3 or len(self.target_currency) != 3:
            raise ValueError("Currency codes must contain three letters.")
        if self.source_currency == self.target_currency:
            raise ValueError("Conversion currencies must be different.")
        if self.rate <= 0:
            raise ValueError("Conversion rate must be positive.")
        if self.observed_at.tzinfo is None or self.observed_at.utcoffset() is None:
            raise ValueError("Conversion timestamp must be timezone-aware.")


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
        if len(account_currency) != 3:
            raise ValueError("Account currency must be a three-letter code.")
        if maximum_rate_age <= timedelta(0):
            raise ValueError("Maximum conversion-rate age must be positive.")
        self._account_currency = account_currency.upper()
        self._specifications = {
            item.instrument.strip().upper(): item for item in specifications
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
        if stop_distance <= 0:
            raise RiskPerUnitCalculationError("Stop-loss distance must be positive.")

        # The contract multiplier states the quote-currency value of a 1.0
        # price move for one position unit. For FX this is base units per lot.
        quote_currency_loss = stop_distance * specification.contract_size
        conversion = self._conversion_rate(specification.quote_currency)
        return quote_currency_loss * conversion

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
            if not item.verified:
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
