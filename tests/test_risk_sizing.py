from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from app.intelligence.context import EvidenceStatus, EvidenceType
from app.risk.sizing import (
    AccountCurrencyRiskCalculator,
    CurrencyConversionRate,
    InstrumentSpecification,
    RiskPerUnitCalculationError,
)
from app.strategies.contracts import (
    EvidenceReference,
    SignalDecision,
    StrategyHorizon,
    StrategySignal,
)

NOW = datetime(2026, 12, 23, 9, 0, tzinfo=UTC)


def make_signal(
    *,
    instrument: str = "EURUSD",
    entry: str = "1.10000",
    stop: str = "1.09500",
) -> StrategySignal:
    return StrategySignal(
        instrument=instrument,
        timeframe="1h",
        horizon=StrategyHorizon.INTRADAY,
        strategy_name="risk_sizing_test",
        strategy_version="1.0.0",
        decision=SignalDecision.BUY,
        rationale="Test proposal.",
        confidence=Decimal("0.8"),
        proposed_entry=Decimal(entry),
        proposed_stop_loss=Decimal(stop),
        proposed_take_profit=Decimal("1.11000"),
        evidence=(
            EvidenceReference(
                evidence_type=EvidenceType.MARKET_CANDLE,
                source="test",
                observed_at=NOW,
                verification_status=EvidenceStatus.VERIFIED,
                is_fresh=True,
                quality_score=Decimal("1"),
            ),
        ),
    )


def fx_specification(
    *,
    instrument: str = "EURUSD",
    quote_currency: str = "USD",
    contract_size: str = "100000",
    verified: bool = True,
) -> InstrumentSpecification:
    return InstrumentSpecification(
        instrument=instrument,
        quote_currency=quote_currency,
        contract_size=Decimal(contract_size),
        price_increment=Decimal("0.0001"),
        position_unit="standard_lot",
        verified=verified,
        source_name="Broker instrument catalogue" if verified else None,
        source_reference="https://broker.example.test/instruments/EURUSD" if verified else None,
        verified_at=NOW if verified else None,
    )


def test_fx_stop_risk_is_converted_into_account_currency():
    calculator = AccountCurrencyRiskCalculator(
        account_currency="UGX",
        specifications=(fx_specification(),),
        conversion_rates=(
            CurrencyConversionRate(
                source_currency="USD",
                target_currency="UGX",
                rate=Decimal("3700"),
                observed_at=NOW,
                verified=True,
                source_name="Independent FX conversion feed",
                source_reference="https://rates.example.test/USD-UGX",
                risk_usable=True,
            ),
        ),
        clock=lambda: NOW,
    )

    # 0.005 price movement * 100,000 base units = USD 500;
    # USD 500 * UGX 3,700 = UGX 1,850,000 per standard lot.
    assert calculator.resolve(make_signal()) == Decimal("1850000.00000")


def test_same_currency_needs_no_external_conversion_rate():
    calculator = AccountCurrencyRiskCalculator(
        account_currency="USD",
        specifications=(fx_specification(),),
        clock=lambda: NOW,
    )

    assert calculator.resolve(make_signal()) == Decimal("500.00000")


def test_inverse_conversion_rate_is_supported():
    calculator = AccountCurrencyRiskCalculator(
        account_currency="UGX",
        specifications=(fx_specification(),),
        conversion_rates=(
            CurrencyConversionRate(
                source_currency="UGX",
                target_currency="USD",
                rate=Decimal("0.00027"),
                observed_at=NOW,
                verified=True,
                source_name="Independent FX conversion feed",
                source_reference="https://rates.example.test/UGX-USD",
                risk_usable=True,
            ),
        ),
        clock=lambda: NOW,
    )

    assert calculator.resolve(make_signal()) == (
        Decimal("500") / Decimal("0.00027")
    )


@pytest.mark.parametrize(
    ("verified", "observed_at"),
    [
        (False, NOW),
        (True, NOW - timedelta(minutes=16)),
        (True, NOW + timedelta(seconds=1)),
    ],
)
def test_unverified_stale_or_future_conversion_rate_fails_closed(
    verified, observed_at
):
    calculator = AccountCurrencyRiskCalculator(
        account_currency="UGX",
        specifications=(fx_specification(),),
        conversion_rates=(
            CurrencyConversionRate(
                source_currency="USD",
                target_currency="UGX",
                rate=Decimal("3700"),
                observed_at=observed_at,
                verified=verified,
                source_name="Independent FX conversion feed" if verified else None,
                source_reference="https://rates.example.test/USD-UGX" if verified else None,
            ),
        ),
        clock=lambda: NOW,
    )

    with pytest.raises(RiskPerUnitCalculationError):
        calculator.resolve(make_signal())


def test_unverified_instrument_specification_fails_closed():
    calculator = AccountCurrencyRiskCalculator(
        account_currency="USD",
        specifications=(fx_specification(verified=False),),
        clock=lambda: NOW,
    )

    with pytest.raises(RiskPerUnitCalculationError, match="not verified"):
        calculator.resolve(make_signal())


def test_unknown_instrument_fails_closed():
    calculator = AccountCurrencyRiskCalculator(
        account_currency="USD",
        specifications=(fx_specification(),),
        clock=lambda: NOW,
    )

    with pytest.raises(RiskPerUnitCalculationError, match="No instrument"):
        calculator.resolve(make_signal(instrument="GBPUSD"))


def test_missing_cross_currency_conversion_fails_closed():
    calculator = AccountCurrencyRiskCalculator(
        account_currency="UGX",
        specifications=(fx_specification(),),
        clock=lambda: NOW,
    )

    with pytest.raises(RiskPerUnitCalculationError, match="No fresh, verified"):
        calculator.resolve(make_signal())


def test_instrument_specification_requires_positive_contract_facts():
    with pytest.raises(ValueError, match="finite and positive"):
        fx_specification(contract_size="0")


def test_conversion_rate_requires_timezone_aware_timestamp():
    with pytest.raises(ValueError, match="timezone-aware"):
        CurrencyConversionRate(
            source_currency="USD",
            target_currency="UGX",
            rate=Decimal("3700"),
            observed_at=datetime(2026, 12, 23, 9, 0),
            verified=True,
        )


@pytest.mark.parametrize(
    ("contract_size", "price_increment"),
    [
        ("NaN", "0.0001"),
        ("Infinity", "0.0001"),
        ("100000", "NaN"),
        ("100000", "0"),
    ],
)
def test_instrument_specification_rejects_non_finite_or_non_positive_values(
    contract_size, price_increment
):
    with pytest.raises(ValueError, match="finite and positive"):
        InstrumentSpecification(
            instrument="EURUSD",
            quote_currency="USD",
            contract_size=Decimal(contract_size),
            price_increment=Decimal(price_increment),
            position_unit="standard_lot",
            verified=True,
        )


@pytest.mark.parametrize("currency", ["US1", "US", "USDD", ""])
def test_instrument_specification_rejects_invalid_currency_codes(currency):
    with pytest.raises(ValueError, match="three-letter currency code"):
        fx_specification(quote_currency=currency)


def test_currency_codes_are_normalized_before_rate_matching():
    calculator = AccountCurrencyRiskCalculator(
        account_currency="ugx",
        specifications=(fx_specification(quote_currency="usd"),),
        conversion_rates=(
            CurrencyConversionRate(
                source_currency="usd",
                target_currency="ugx",
                rate=Decimal("3700"),
                observed_at=NOW,
                verified=True,
                source_name="Independent FX conversion feed",
                source_reference="https://rates.example.test/USD-UGX",
                risk_usable=True,
            ),
        ),
        clock=lambda: NOW,
    )

    assert calculator.resolve(make_signal()) == Decimal("1850000.00000")


def test_conversion_rate_rejects_non_finite_values():
    with pytest.raises(ValueError, match="finite and positive"):
        CurrencyConversionRate(
            source_currency="USD",
            target_currency="UGX",
            rate=Decimal("Infinity"),
            observed_at=NOW,
            verified=True,
        )



def test_verified_instrument_specification_requires_source_provenance():
    with pytest.raises(ValueError, match="source provenance"):
        InstrumentSpecification(
            instrument="EURUSD",
            quote_currency="USD",
            contract_size=Decimal("100000"),
            price_increment=Decimal("0.0001"),
            position_unit="standard_lot",
            verified=True,
        )


def test_verified_conversion_rate_requires_source_provenance():
    with pytest.raises(ValueError, match="source provenance"):
        CurrencyConversionRate(
            source_currency="USD",
            target_currency="UGX",
            rate=Decimal("3700"),
            observed_at=NOW,
            verified=True,
        )



def test_trusted_market_reference_rate_is_not_used_for_broker_risk_sizing():
    calculator = AccountCurrencyRiskCalculator(
        account_currency="UGX",
        specifications=(fx_specification(),),
        conversion_rates=(
            CurrencyConversionRate(
                source_currency="USD",
                target_currency="UGX",
                rate=Decimal("3700"),
                observed_at=NOW,
                verified=True,
                source_name="Twelve Data",
                source_reference="https://api.twelvedata.com/exchange_rate?symbol=USD/UGX",
                risk_usable=False,
            ),
        ),
        clock=lambda: NOW,
    )

    with pytest.raises(RiskPerUnitCalculationError, match="No fresh, verified"):
        calculator.resolve(make_signal())
