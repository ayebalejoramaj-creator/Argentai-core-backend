import os
import secrets
from collections.abc import AsyncIterator, Generator
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta

from fastapi import FastAPI, Header, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.approvals.routes import router as approvals_router
from app.assistant.chart_routes import router as assistant_chart_router
from app.assistant.news_routes import router as assistant_news_router
from app.assistant.routes import router as assistant_router
from app.assistant.voice_routes import router as assistant_voice_router
from app.auth.routes import router as auth_router
from app.auth.workspace import router as workspace_router
from app.core.config import settings
from app.db.session import get_session_factory
from app.diagnostics.checks import run_runtime_checks
from app.diagnostics.market_data import router as market_data_diagnostics_router
from app.goals.routes import router as goals_router
from app.journal.routes import router as journal_router
from app.market_data.bootstrap import (
    create_market_data_ingestion_service,
    create_reference_rate_provider,
    create_twelve_data_exchange_rate_provider,
)
from app.market_data.service import MarketDataService
from app.market_data.storage import MarketDataStorageService
from app.news.bootstrap import create_news_ingestion_service
from app.news.news_routes import router as news_router
from app.news.routes import router as economic_events_router
from app.risk.account_routes import router as account_router
from app.strategies.routes import router as strategies_router


class MarketDataCollectionRequest(BaseModel):
    provider_name: str = Field(default="twelve_data", min_length=1, max_length=100)
    instrument: str = Field(default="EUR/USD", min_length=3, max_length=30)
    timeframe: str = Field(default="1h", min_length=1, max_length=10)
    lookback_hours: int = Field(default=24, ge=1, le=168)


@asynccontextmanager
async def lifespan(application: FastAPI) -> AsyncIterator[None]:
    """Initialise shared services when each application worker starts."""

    market_data_ingestion = create_market_data_ingestion_service()
    reference_rate_provider = create_reference_rate_provider()
    news_ingestion = create_news_ingestion_service()

    application.state.market_data_ingestion = market_data_ingestion
    application.state.market_data_providers = (
        market_data_ingestion.registry.list_providers()
    )
    application.state.reference_rate_provider = reference_rate_provider
    application.state.live_exchange_rate_provider = (
        create_twelve_data_exchange_rate_provider()
    )
    application.state.news_ingestion = news_ingestion
    # Instrument facts and conversion observations are injected only when a
    # verified source is configured. Empty inputs deliberately fail closed.
    application.state.instrument_specifications = ()
    application.state.currency_conversion_rates = ()

    yield


app = FastAPI(
    title="Argentai",
    description=(
        "AI trading intelligence, market analysis, "
        "decision support and supervised trading platform."
    ),
    version="0.1.0",
    lifespan=lifespan,
)

app.include_router(market_data_diagnostics_router)
app.include_router(economic_events_router)
app.include_router(assistant_router)
app.include_router(assistant_chart_router)
app.include_router(assistant_news_router)
app.include_router(assistant_voice_router)
app.include_router(news_router)
app.include_router(approvals_router)
app.include_router(goals_router)
app.include_router(account_router)
app.include_router(journal_router)
app.include_router(auth_router)
app.include_router(workspace_router)
app.include_router(strategies_router)


def verify_diagnostic_key(diagnostic_key: str) -> None:
    expected_key = os.getenv("MARKET_DATA_DIAGNOSTIC_TOKEN", "").strip()

    if not expected_key:
        raise HTTPException(
            status_code=503,
            detail="Market-data diagnostic access is not configured.",
        )

    if not diagnostic_key or not secrets.compare_digest(
        diagnostic_key,
        expected_key,
    ):
        raise HTTPException(
            status_code=401,
            detail="A valid diagnostic key is required.",
        )


def get_database_session() -> Generator[Session, None, None]:
    try:
        session = get_session_factory()()
    except RuntimeError as exc:
        raise HTTPException(
            status_code=503,
            detail="Market-data database storage is not configured.",
        ) from exc

    try:
        yield session
    finally:
        session.close()


@app.get("/", tags=["System"])
async def root():
    return {
        "service": "Argentai",
        "status": "online",
        "mode": settings.trading_mode,
        "live_trading_enabled": False,
    }


@app.get("/health", tags=["System"])
async def health():
    return {
        "status": "healthy",
        "service": "argentai-backend",
    }


def _assistant_memory_status() -> str:
    """Check memory tables on the database connection used by this deployment."""
    try:
        with get_session_factory()() as session:
            session.execute(text("SELECT 1 FROM assistant_conversations LIMIT 0"))
            session.execute(text("SELECT 1 FROM assistant_messages LIMIT 0"))
            session.execute(text("SELECT 1 FROM memory_records LIMIT 0"))
    except (SQLAlchemyError, RuntimeError):
        return "unavailable"

    return "schema_available"


@app.get("/api/v1/status", tags=["System"])
async def system_status():
    providers = getattr(app.state, "market_data_providers", [])
    memory_status = _assistant_memory_status()
    live_rate_provider = getattr(
        app.state, "live_exchange_rate_provider", None
    )
    instrument_specs = getattr(app.state, "instrument_specifications", ())
    broker_conversion_rates = getattr(
        app.state, "currency_conversion_rates", ()
    )
    status_now = datetime.now(UTC)
    broker_risk_inputs_ready = bool(instrument_specs) and all(
        specification.verified
        and (
            specification.quote_currency == settings.risk_account_currency.upper()
            or any(
                item.verified
                and item.risk_usable
                and (
                    (
                        item.source_currency == specification.quote_currency
                        and item.target_currency == settings.risk_account_currency.upper()
                    )
                    or (
                        item.source_currency == settings.risk_account_currency.upper()
                        and item.target_currency == specification.quote_currency
                    )
                )
                and timedelta(0) <= status_now - item.observed_at <= timedelta(minutes=15)
                for item in broker_conversion_rates
            )
        )
        for specification in instrument_specs
    )

    return {
        "name": "Argentai",
        "version": "0.1.0",
        "mode": settings.trading_mode,
        "live_trading_enabled": False,
        "trading_authority": "HUMAN_APPROVAL_REQUIRED",
        "architecture": "MODULAR_MONOLITH",
        "systems": {
            "intelligence": "implemented_initial",
            "memory": memory_status,
            "knowledge": "implemented_initial",
            "market_data": (
                "credentials_configured_connectivity_unverified"
                if providers
                else "awaiting_provider_credentials"
            ),
            "live_currency_reference_rates": (
                "credentials_configured_connectivity_unverified"
                if live_rate_provider is not None
                else "not_configured"
            ),
            "broker_risk_sizing_inputs": (
                "configured"
                if broker_risk_inputs_ready
                else (
                    "awaiting_broker_conversion_rate"
                    if instrument_specs
                    else "awaiting_verified_instrument_specifications"
                )
            ),
            "strategies": "implemented_initial_read_only",
            "risk_management": "implemented_initial",
            "trading_journal": "implemented_initial",
            "approvals": "implemented_preview",
            "monitoring": "diagnostics_available",
        },
    }


@app.get("/api/v1/diagnostics/database", tags=["Diagnostics"])
async def diagnose_database_connection(
    diagnostic_key: str = Header(
        default="",
        alias="X-Argentai-Diagnostic-Key",
    ),
):
    """Verify database connectivity with a read-only SELECT 1 query."""

    verify_diagnostic_key(diagnostic_key)

    try:
        session = get_session_factory()()
    except RuntimeError as exc:
        raise HTTPException(
            status_code=503,
            detail="Database connection is not configured.",
        ) from exc

    try:
        result = session.execute(text("SELECT 1")).scalar_one()
        if result != 1:
            raise RuntimeError("Unexpected database diagnostic result.")
    except Exception as exc:
        session.rollback()
        raise HTTPException(
            status_code=502,
            detail="Database connection test failed.",
        ) from exc
    finally:
        session.close()

    return {
        "status": "connected",
        "database": "postgresql",
        "read_only_check": "SELECT 1",
    }


@app.get("/api/v1/diagnostics/connectivity", tags=["Diagnostics"])
async def diagnose_system_connectivity(
    request: Request,
    diagnostic_key: str = Header(
        default="",
        alias="X-Argentai-Diagnostic-Key",
    ),
):
    """Return a protected, read-only system connectivity snapshot."""

    verify_diagnostic_key(diagnostic_key)
    return run_runtime_checks(request.app)


@app.get("/api/v1/market-data/providers", tags=["Market Data"])
async def market_data_providers():
    """Show registered provider names without exposing credentials."""

    providers = getattr(app.state, "market_data_providers", [])

    return {
        "status": "registered" if providers else "not_configured",
        "connectivity_status": "NOT_TESTED" if providers else "NOT_CONFIGURED",
        "count": len(providers),
        "providers": providers,
    }


@app.get(
    "/api/v1/market-data/reference-rates",
    tags=["Market Data"],
)
async def get_reference_rates(
    base: str = Query(default="EUR", min_length=3, max_length=3),
    quotes: str | None = Query(default=None, max_length=100),
):
    """Return daily reference rates, not executable market prices."""

    provider = getattr(app.state, "reference_rate_provider", None)

    if provider is None:
        raise HTTPException(
            status_code=503,
            detail="Reference-rate provider is unavailable.",
        )

    quote_currencies = None

    if quotes:
        quote_currencies = [
            currency.strip()
            for currency in quotes.split(",")
            if currency.strip()
        ]

    try:
        rates = await provider.fetch_latest_rates(
            base=base,
            quotes=quote_currencies,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=422,
            detail=str(exc),
        ) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=502,
            detail="Daily reference-rate provider request failed.",
        ) from exc

    return {
        "status": "success",
        "provider": "frankfurter",
        "data_classification": (
            "DAILY_REFERENCE_RATE_NOT_EXECUTABLE_PRICE"
        ),
        "base": base.strip().upper(),
        "count": len(rates),
        "rates": [
            {
                "base": rate.base,
                "quote": rate.quote,
                "rate": str(rate.rate),
                "rate_date": rate.rate_date.isoformat(),
                "received_at": rate.received_at.isoformat(),
                "provider": rate.provider_name,
                "source_reference": rate.source_reference,
            }
            for rate in rates
        ],
    }


@app.post("/api/v1/market-data/collect", tags=["Market Data"])
async def collect_and_store_market_data(
    request: MarketDataCollectionRequest,
    diagnostic_key: str = Header(
        default="",
        alias="X-Argentai-Diagnostic-Key",
    ),
):
    """Collect validated candles and persist them in PostgreSQL."""

    verify_diagnostic_key(diagnostic_key)

    ingestion = getattr(app.state, "market_data_ingestion", None)
    if ingestion is None:
        raise HTTPException(
            status_code=503,
            detail="Market-data ingestion service is unavailable.",
        )

    provider_name = request.provider_name.strip().lower()
    available_providers = ingestion.registry.list_providers()

    if provider_name not in available_providers:
        raise HTTPException(
            status_code=404,
            detail="The requested market-data provider is not registered.",
        )

    end = datetime.now(UTC)
    start = end - timedelta(hours=request.lookback_hours)

    try:
        session = get_session_factory()()
    except RuntimeError as exc:
        raise HTTPException(
            status_code=503,
            detail="Market-data database storage is not configured.",
        ) from exc

    try:
        storage = MarketDataStorageService(session)
        service = MarketDataService(
            ingestion=ingestion,
            storage=storage,
        )

        saved_observations = await service.collect_and_store_candles(
            provider_name=provider_name,
            instrument=request.instrument.strip().upper(),
            timeframe=request.timeframe.strip().lower(),
            start=start,
            end=end,
        )

        session.commit()

    except Exception as exc:
        session.rollback()
        raise HTTPException(
            status_code=502,
            detail="Market-data collection or database persistence failed.",
        ) from exc

    finally:
        session.close()

    return {
        "status": "success",
        "provider": provider_name,
        "instrument": request.instrument.strip().upper(),
        "timeframe": request.timeframe.strip().lower(),
        "requested_from": start.isoformat(),
        "requested_to": end.isoformat(),
        "saved_observations": saved_observations,
        "storage": "postgresql",
    }


@app.get("/api/v1/market-data/test", tags=["Market Data"])
async def test_market_data(
    diagnostic_key: str = Header(
        default="",
        alias="X-Argentai-Diagnostic-Key",
    ),
):
    """Fetch a small, fixed EUR/USD sample from Twelve Data."""

    verify_diagnostic_key(diagnostic_key)

    ingestion = getattr(app.state, "market_data_ingestion", None)
    if ingestion is None:
        raise HTTPException(
            status_code=503,
            detail="Market-data ingestion service is unavailable.",
        )

    end = datetime.now(UTC)
    start = end - timedelta(hours=24)

    try:
        candles = await ingestion.collect_candles(
            provider_name="twelve_data",
            instrument="EUR/USD",
            timeframe="1h",
            start=start,
            end=end,
        )
    except Exception as exc:
        raise HTTPException(
            status_code=502,
            detail=(
                "Twelve Data candle request failed: "
                f"{type(exc).__name__}: {str(exc)[:300]}"
            ),
        ) from exc

    return {
        "status": "success" if candles else "no_data",
        "provider": "twelve_data",
        "instrument": "EUR/USD",
        "timeframe": "1h",
        "requested_from": start.isoformat(),
        "requested_to": end.isoformat(),
        "returned_candles": len(candles),
        "candles": [
            {
                "timestamp": candle.timestamp.isoformat(),
                "open": str(candle.open),
                "high": str(candle.high),
                "low": str(candle.low),
                "close": str(candle.close),
            }
            for candle in candles[-5:]
        ],
    }
