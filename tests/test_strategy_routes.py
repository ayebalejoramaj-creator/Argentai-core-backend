from datetime import UTC, datetime, timedelta
from decimal import Decimal

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import app.db.models  # noqa: F401
from app.auth.neon import AuthenticatedUser, require_argentai_owner
from app.db.base import Base
from app.db.session import get_db
from app.knowledge.service import KnowledgeService
from app.main import app
from app.market_data.models import MarketDataRecord
from app.market_data.providers import MarketCandle
from app.news.models import EconomicEvent, NewsArticle
from app.news.providers import EconomicEventData, NewsArticleData
from app.risk.account_models import AccountSettings
from app.risk.sizing import CurrencyConversionRate, InstrumentSpecification


class FakeRegistry:
    def list_providers(self):
        return ["test-provider"]


class FakeIngestion:
    registry = FakeRegistry()

    async def collect_quote(self, *, provider_name, instrument):
        return None

    async def collect_candles(
        self,
        *,
        provider_name,
        instrument,
        timeframe,
        start,
        end,
    ):
        now = datetime.now(UTC)
        candles = []
        for index in range(60):
            close = Decimal("1.1000") + Decimal(index) / Decimal("10000")
            candles.append(
                MarketCandle(
                    instrument=instrument,
                    timeframe=timeframe,
                    timestamp=now - timedelta(hours=60 - index),
                    open=close,
                    high=close + Decimal("0.0010"),
                    low=close - Decimal("0.0010"),
                    close=close,
                    source_reference=f"fake-candle-{index}",
                    provider_name=provider_name,
                )
            )
        return candles


class FakeNewsRegistry:
    def list_providers(self):
        return ["official_rss", "showmytrades"]


class FakeNewsIngestion:
    registry = FakeNewsRegistry()

    async def collect_news(self, *, provider_name, start, end):
        now = datetime.now(UTC)
        return [
            NewsArticleData(
                provider=provider_name,
                external_id="route-news-1",
                headline="Central bank policy statement",
                summary="Official statement summary.",
                url="https://example.test/policy",
                published_at=now,
                category="central_bank",
                received_at=now,
            )
        ]

    async def collect_economic_events(self, *, provider_name, start, end):
        now = datetime.now(UTC)
        return [
            EconomicEventData(
                provider=provider_name,
                external_id="route-event-1",
                event_name="Inflation release",
                country_code="US",
                currency="USD",
                scheduled_at=now,
                actual_value="3.1",
                forecast_value="3.0",
                impact_level="high",
                source_url="https://example.test/calendar",
                received_at=now,
            )
        ]


def _install_test_db():
    engine = create_engine(
        "sqlite+pysqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    def override_get_db():
        session = factory()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = override_get_db
    return engine


def _cleanup(engine):
    app.dependency_overrides.clear()
    engine.dispose()


def _analysis_payload():
    return {
        "provider_name": "test-provider",
        "instrument": "EURUSD",
        "timeframe": "1h",
        "lookback_hours": 500,
        "risk_policy": {
            "account_currency": "USD",
            "capital": "10000000",
            "risk_per_trade": "500000",
            "daily_loss_limit": "1000000",
            "weekly_loss_limit": "2000000",
            "max_open_trades": 20,
            "minimum_reward_risk": "0.5",
        },
        "account_state": {
            "daily_loss": "99",
            "weekly_loss": "299",
            "open_trades": 2,
            "open_risk_reserved": "99",
        },
    }


def test_strategy_analysis_endpoint_requires_owner_authentication():
    # The route resolves its database dependency before the auth dependency.
    # Supply an isolated database so this test verifies the 401 response rather
    # than failing because the local test process has no Neon DATABASE_URL.
    engine = _install_test_db()
    try:
        with TestClient(app) as client:
            response = client.post("/api/v1/strategies/analyse", json={})
    finally:
        _cleanup(engine)

    assert response.status_code == 401


def test_strategy_analysis_endpoint_uses_persistent_ledger_not_request_values(monkeypatch):
    monkeypatch.setattr(
        "app.main.create_market_data_ingestion_service",
        FakeIngestion,
    )
    monkeypatch.setattr(
        "app.main.create_news_ingestion_service",
        FakeNewsIngestion,
    )
    engine = _install_test_db()
    knowledge_session = sessionmaker(bind=engine)()
    knowledge_session.add(
        AccountSettings(
            owner_user_id="owner-123",
            capital=Decimal("1000000"),
            currency="UGX",
        )
    )
    knowledge = KnowledgeService(knowledge_session)
    source = knowledge.create_source(
        name="Trusted Central Bank",
        source_type="OFFICIAL",
        reference="https://example.test/central-bank",
        trust_status="TRUSTED",
    )
    knowledge.create_document(
        title="Monetary Policy Reference",
        category="monetary_policy",
        document_type="reference",
        content="Verified central-bank policy reference.",
        source_name=source.name,
        source_reference=source.reference,
        verification_status="VERIFIED",
    )
    knowledge_session.commit()
    knowledge_session.close()
    app.dependency_overrides[require_argentai_owner] = (
        lambda: AuthenticatedUser(id="owner-123")
    )

    try:
        with TestClient(app) as client:
            response = client.post(
                "/api/v1/strategies/analyse",
                json=_analysis_payload(),
            )
        with sessionmaker(bind=engine)() as saved_session:
            assert saved_session.query(MarketDataRecord).count() == 60
            assert saved_session.query(NewsArticle).count() == 1
            assert saved_session.query(EconomicEvent).count() == 1
    finally:
        _cleanup(engine)

    assert response.status_code == 200
    payload = response.json()
    assert payload["candles_received"] == 60
    assert payload["candles_stored"] == 60
    assert payload["quotes_stored"] == 0
    assert payload["news_stored"] == 1
    assert payload["economic_events_stored"] == 1
    assert payload["quotes_received"] == 0
    assert payload["news_received"] == 1
    assert payload["economic_events_received"] == 1
    assert payload["knowledge_references_received"] == 1
    assert payload["evidence_status_counts"]["verified"] == 1
    assert payload["evidence_status_counts"]["unverified"] == 62
    assert len(payload["evaluations"]) == 6
    assert all(item["market_regime"] for item in payload["evaluations"])
    assert all(item["market_regime_reason"] for item in payload["evaluations"])
    assert payload["risk_policy_source"] == "OWNER_ACCOUNT_SETTINGS"
    assert payload["request_risk_policy_ignored"] is True
    assert payload["risk_policy"] == {
        "account_currency": "UGX",
        "capital": "1000000.00000000",
        "risk_per_trade": "2500.00000000",
        "daily_loss_limit": "10000.00000000",
        "weekly_loss_limit": "30000.00000000",
        "max_open_trades": 2,
        "minimum_reward_risk": "2",
    }
    assert payload["account_state_source"] == "PERSISTENT_JOURNAL_LEDGER"
    assert payload["request_account_state_ignored"] is True
    assert payload["pending_proposals_reserved"] == 0
    assert payload["account_state"]["daily_loss"] == "0"
    assert payload["account_state"]["weekly_loss"] == "0"
    assert payload["account_state"]["open_trades"] == 0
    assert payload["ledger_complete"] is True
    assert payload["risk_per_unit_source"] == "MISSING_VERIFIED_INSTRUMENT_SPECIFICATION"
    assert payload["human_approval_required"] is True
    assert payload["trade_created"] is False
    assert payload["order_submitted"] is False
    assert payload["execution_enabled"] is False

    directional = [
        item for item in payload["evaluations"]
        if item["signal"] and item["signal"]["decision"] != "NO_TRADE"
    ]
    assert directional
    assert all(
        "UNVERIFIED_EVIDENCE" in item["risk_assessment"]["rejection_reasons"]
        for item in directional
    )
    assert all(
        "INVALID_RISK_INPUT" in item["risk_assessment"]["rejection_reasons"]
        for item in directional
    )


def test_strategy_analysis_endpoint_uses_configured_risk_resolver(monkeypatch):
    monkeypatch.setattr(
        "app.main.create_market_data_ingestion_service",
        FakeIngestion,
    )
    monkeypatch.setattr(
        "app.main.create_news_ingestion_service",
        FakeNewsIngestion,
    )
    engine = _install_test_db()
    app.dependency_overrides[require_argentai_owner] = (
        lambda: AuthenticatedUser(id="owner-123")
    )
    previous_resolver = getattr(app.state, "risk_per_unit_resolver", None)
    app.state.risk_per_unit_resolver = lambda signal: Decimal("2")

    try:
        with TestClient(app) as client:
            response = client.post(
                "/api/v1/strategies/analyse",
                json=_analysis_payload(),
            )
    finally:
        _cleanup(engine)
        if previous_resolver is None:
            delattr(app.state, "risk_per_unit_resolver")
        else:
            app.state.risk_per_unit_resolver = previous_resolver

    assert response.status_code == 200
    payload = response.json()
    assert payload["risk_per_unit_source"] == (
        "APP_CONFIGURED_RESOLVER_NOT_INDEPENDENTLY_VERIFIED"
    )
    directional = [
        item for item in payload["evaluations"]
        if item["signal"] and item["signal"]["decision"] != "NO_TRADE"
    ]
    assert directional
    assert all(
        "INVALID_RISK_INPUT" not in item["risk_assessment"]["rejection_reasons"]
        for item in directional
    )
    assert all(
        "UNVERIFIED_EVIDENCE" in item["risk_assessment"]["rejection_reasons"]
        for item in directional
    )
    assert payload["trade_created"] is False
    assert payload["order_submitted"] is False
    assert payload["execution_enabled"] is False


def test_strategy_analysis_uses_one_active_matching_goal_for_horizon_priority(monkeypatch):
    monkeypatch.setattr(
        "app.main.create_market_data_ingestion_service",
        FakeIngestion,
    )
    monkeypatch.setattr(
        "app.main.create_news_ingestion_service",
        FakeNewsIngestion,
    )
    engine = _install_test_db()
    app.dependency_overrides[require_argentai_owner] = (
        lambda: AuthenticatedUser(id="owner-123")
    )

    try:
        with TestClient(app) as client:
            goal_response = client.post(
                "/api/v1/goals",
                json={
                    "target_amount": "1000",
                    "currency": "UGX",
                    "environment": "DEMO",
                    "period": "MONTHLY",
                    "effective_from": "2026-01-01T00:00:00Z",
                },
            )
            assert goal_response.status_code == 201

            response = client.post(
                "/api/v1/strategies/analyse",
                json=_analysis_payload(),
            )
    finally:
        _cleanup(engine)

    assert response.status_code == 200
    payload = response.json()
    assert payload["goal_context"]["goal_priority_applied"] is True
    assert payload["goal_context"]["period"] == "MONTHLY"
    assert payload["goal_context"]["currency"] == "UGX"
    assert payload["strategy_horizon_priority"] == [
        "INTRADAY",
        "LONG_TERM",
        "SHORT_TERM",
    ]
    assert payload["evaluations"][0]["strategy_name"] in {
        "core_breakout_retest",
        "core_range_trading",
        "intraday_ema_20_50",
    }
    assert payload["human_approval_required"] is True
    assert payload["trade_created"] is False
    assert payload["order_submitted"] is False



def test_strategy_analysis_endpoint_passes_verified_sizing_inputs(monkeypatch):
    monkeypatch.setattr(
        "app.main.create_market_data_ingestion_service",
        FakeIngestion,
    )
    monkeypatch.setattr(
        "app.main.create_news_ingestion_service",
        FakeNewsIngestion,
    )
    engine = _install_test_db()
    app.dependency_overrides[require_argentai_owner] = (
        lambda: AuthenticatedUser(id="owner-123")
    )
    previous_specs = getattr(app.state, "instrument_specifications", ())
    previous_rates = getattr(app.state, "currency_conversion_rates", ())
    previous_resolver = getattr(app.state, "risk_per_unit_resolver", None)
    app.state.instrument_specifications = (
        InstrumentSpecification(
            instrument="EURUSD",
            quote_currency="USD",
            contract_size=Decimal("100000"),
            price_increment=Decimal("0.0001"),
            position_unit="standard_lot",
            verified=True,
            source_name="Broker instrument catalogue",
            source_reference="https://broker.example.test/instruments/EURUSD",
            verified_at=datetime.now(UTC),
        ),
    )
    app.state.currency_conversion_rates = (
        CurrencyConversionRate(
            source_currency="USD",
            target_currency="UGX",
            rate=Decimal("3700"),
            observed_at=datetime.now(UTC),
            verified=True,
            source_name="Independent FX conversion feed",
            source_reference="https://rates.example.test/USD-UGX",
            risk_usable=True,
        ),
    )
    if hasattr(app.state, "risk_per_unit_resolver"):
        delattr(app.state, "risk_per_unit_resolver")

    try:
        with TestClient(app) as client:
            # Lifespan initializes defaults, so inject test-only verified facts
            # after startup and before the strategy route reads application state.
            app.state.instrument_specifications = (
                InstrumentSpecification(
                    instrument="EURUSD",
                    quote_currency="USD",
                    contract_size=Decimal("100000"),
                    price_increment=Decimal("0.0001"),
                    position_unit="standard_lot",
                    verified=True,
                    source_name="Broker instrument catalogue",
                    source_reference="https://broker.example.test/instruments/EURUSD",
                    verified_at=datetime.now(UTC),
                ),
            )
            app.state.currency_conversion_rates = (
                CurrencyConversionRate(
                    source_currency="USD",
                    target_currency="UGX",
                    rate=Decimal("3700"),
                    observed_at=datetime.now(UTC),
                    verified=True,
                    source_name="Independent FX conversion feed",
                    source_reference="https://rates.example.test/USD-UGX",
                    risk_usable=True,
                ),
            )
            response = client.post(
                "/api/v1/strategies/analyse",
                json=_analysis_payload(),
            )
    finally:
        _cleanup(engine)
        app.state.instrument_specifications = previous_specs
        app.state.currency_conversion_rates = previous_rates
        if previous_resolver is not None:
            app.state.risk_per_unit_resolver = previous_resolver

    assert response.status_code == 200
    payload = response.json()
    assert payload["risk_per_unit_source"] == (
        "VERIFIED_INSTRUMENT_AND_BROKER_CONVERSION_RATE"
    )
    sizing_inputs = payload["risk_sizing_inputs"]
    assert sizing_inputs["instrument_specifications_received"] == 1
    assert sizing_inputs["conversion_rates_received"] == 1
    assert sizing_inputs["risk_usable_conversion_rates_received"] == 1
    assert sizing_inputs["maximum_conversion_rate_age_seconds"] == 900
    assert payload["live_conversion_rate_status"] == (
        "BROKER_CONVERSION_RATE_AVAILABLE"
    )
    assert sizing_inputs["instrument_specifications"][0]["source_name"] == (
        "Broker instrument catalogue"
    )
    assert sizing_inputs["currency_conversion_rates"][0]["source_name"] == (
        "Independent FX conversion feed"
    )
    directional = [
        item for item in payload["evaluations"]
        if item["signal"] and item["signal"]["decision"] != "NO_TRADE"
    ]
    assert directional
    assert all(
        item["risk_assessment"]["risk_per_unit"] is not None
        and Decimal(item["risk_assessment"]["risk_per_unit"]) > 0
        for item in directional
    )
    assert all(
        "INVALID_RISK_INPUT" not in item["risk_assessment"]["rejection_reasons"]
        for item in directional
    )
    assert all(
        "UNVERIFIED_EVIDENCE" in item["risk_assessment"]["rejection_reasons"]
        for item in directional
    )


def test_strategy_route_uses_live_market_rate_for_context_but_not_risk_approval(
    monkeypatch,
):
    monkeypatch.setattr(
        "app.main.create_market_data_ingestion_service",
        FakeIngestion,
    )
    monkeypatch.setattr(
        "app.main.create_news_ingestion_service",
        FakeNewsIngestion,
    )
    engine = _install_test_db()
    app.dependency_overrides[require_argentai_owner] = (
        lambda: AuthenticatedUser(id="owner-123")
    )
    previous_specs = getattr(app.state, "instrument_specifications", ())
    previous_rates = getattr(app.state, "currency_conversion_rates", ())
    previous_provider = getattr(app.state, "live_exchange_rate_provider", None)

    class FakeLiveRateProvider:
        async def fetch_rate(self, source_currency, target_currency):
            return CurrencyConversionRate(
                source_currency=source_currency,
                target_currency=target_currency,
                rate=Decimal("3700"),
                observed_at=datetime.now(UTC),
                verified=True,
                source_name="twelve_data",
                source_reference=(
                    "https://api.twelvedata.com/exchange_rate?symbol=USD/UGX"
                ),
                risk_usable=False,
            )

    try:
        with TestClient(app) as client:
            app.state.instrument_specifications = (
                InstrumentSpecification(
                    instrument="EURUSD",
                    quote_currency="USD",
                    contract_size=Decimal("100000"),
                    price_increment=Decimal("0.0001"),
                    position_unit="standard_lot",
                    verified=True,
                    source_name="Broker instrument catalogue",
                    source_reference=(
                        "https://broker.example.test/instruments/EURUSD"
                    ),
                    verified_at=datetime.now(UTC),
                ),
            )
            app.state.currency_conversion_rates = ()
            app.state.live_exchange_rate_provider = FakeLiveRateProvider()
            response = client.post(
                "/api/v1/strategies/analyse",
                json=_analysis_payload(),
            )
    finally:
        _cleanup(engine)
        app.state.instrument_specifications = previous_specs
        app.state.currency_conversion_rates = previous_rates
        app.state.live_exchange_rate_provider = previous_provider

    assert response.status_code == 200
    payload = response.json()
    assert payload["live_conversion_rate_status"] == (
        "MARKET_REFERENCE_ONLY_NOT_USED_FOR_RISK"
    )
    rate = payload["risk_sizing_inputs"]["currency_conversion_rates"][0]
    assert rate["source_name"] == "twelve_data"
    assert rate["risk_usable"] is False
    directional = [
        item for item in payload["evaluations"]
        if item["signal"] and item["signal"]["decision"] != "NO_TRADE"
    ]
    assert directional
    assert all(
        "INVALID_RISK_INPUT" in item["risk_assessment"]["rejection_reasons"]
        for item in directional
    )


class FakeLiveReferenceRateProvider:
    async def fetch_rate(self, source_currency, target_currency):
        now = datetime.now(UTC)
        return CurrencyConversionRate(
            source_currency=source_currency,
            target_currency=target_currency,
            rate=Decimal("3700"),
            observed_at=now,
            verified=True,
            source_name="Twelve Data",
            source_reference="https://api.twelvedata.com/exchange_rate?symbol=USD/UGX",
            risk_usable=False,
        )


def test_strategy_route_keeps_market_reference_out_of_broker_risk_sizing(monkeypatch):
    monkeypatch.setattr(
        "app.main.create_market_data_ingestion_service",
        FakeIngestion,
    )
    monkeypatch.setattr(
        "app.main.create_news_ingestion_service",
        FakeNewsIngestion,
    )
    engine = _install_test_db()
    app.dependency_overrides[require_argentai_owner] = (
        lambda: AuthenticatedUser(id="owner-123")
    )
    previous = {
        "instrument_specifications": getattr(
            app.state, "instrument_specifications", ()
        ),
        "currency_conversion_rates": getattr(
            app.state, "currency_conversion_rates", ()
        ),
        "live_exchange_rate_provider": getattr(
            app.state, "live_exchange_rate_provider", None
        ),
    }

    try:
        with TestClient(app) as client:
            app.state.instrument_specifications = (
                InstrumentSpecification(
                    instrument="EURUSD",
                    quote_currency="USD",
                    contract_size=Decimal("100000"),
                    price_increment=Decimal("0.0001"),
                    position_unit="standard_lot",
                    verified=True,
                    source_name="Broker instrument catalogue",
                    source_reference="https://broker.example.test/EURUSD",
                    verified_at=datetime.now(UTC),
                ),
            )
            app.state.currency_conversion_rates = ()
            app.state.live_exchange_rate_provider = (
                FakeLiveReferenceRateProvider()
            )
            response = client.post(
                "/api/v1/strategies/analyse",
                json=_analysis_payload(),
            )
    finally:
        _cleanup(engine)
        app.state.instrument_specifications = previous[
            "instrument_specifications"
        ]
        app.state.currency_conversion_rates = previous[
            "currency_conversion_rates"
        ]
        app.state.live_exchange_rate_provider = previous[
            "live_exchange_rate_provider"
        ]

    assert response.status_code == 200
    payload = response.json()
    assert payload["live_conversion_rate_status"] == (
        "MARKET_REFERENCE_ONLY_NOT_USED_FOR_RISK"
    )
    assert payload["risk_per_unit_source"] == (
        "MARKET_REFERENCE_ONLY_NOT_RISK_USABLE"
    )
    assert payload["risk_sizing_inputs"]["conversion_rates_received"] == 1
    assert payload["risk_sizing_inputs"]["risk_usable_conversion_rates_received"] == 0
    directional = [
        item for item in payload["evaluations"]
        if item["signal"] and item["signal"]["decision"] != "NO_TRADE"
    ]
    assert directional
    assert all(
        "INVALID_RISK_INPUT" in item["risk_assessment"]["rejection_reasons"]
        for item in directional
    )
