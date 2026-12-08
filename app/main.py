
import os
import secrets
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta

from fastapi import FastAPI, Header, HTTPException

from app.market_data.bootstrap import create_market_data_ingestion_service


@asynccontextmanager
async def lifespan(application: FastAPI) -> AsyncIterator[None]:
    """Initialise shared services when each application worker starts."""

    market_data_ingestion = create_market_data_ingestion_service()

    application.state.market_data_ingestion = market_data_ingestion
    application.state.market_data_providers = (
        market_data_ingestion.registry.list_providers()
    )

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


@app.get("/", tags=["System"])
async def root():
    return {
        "service": "Argentai",
        "status": "online",
        "mode": "DEMO_ONLY",
        "live_trading_enabled": False,
    }


@app.get("/health", tags=["System"])
async def health():
    return {
        "status": "healthy",
        "service": "argentai-backend",
    }


@app.get("/api/v1/status", tags=["System"])
async def system_status():
    providers = getattr(app.state, "market_data_providers", [])

    return {
        "name": "Argentai",
        "version": "0.1.0",
        "mode": "DEMO_ONLY",
        "live_trading_enabled": False,
        "trading_authority": "HUMAN_APPROVAL_REQUIRED",
        "architecture": "MODULAR_MONOLITH",
        "systems": {
            "intelligence": "planned",
            "memory": "planned",
            "knowledge": "planned",
            "market_data": (
                "configured"
                if providers
                else "awaiting_provider_credentials"
            ),
            "strategies": "planned",
            "risk_management": "planned",
            "trading_journal": "planned",
            "approvals": "planned",
            "monitoring": "planned",
        },
    }


@app.get("/api/v1/market-data/providers", tags=["Market Data"])
async def market_data_providers():
    """Show registered provider names without exposing credentials."""

    providers = getattr(app.state, "market_data_providers", [])

    return {
        "status": "configured" if providers else "not_configured",
        "count": len(providers),
        "providers": providers,
    }


@app.get("/api/v1/market-data/test", tags=["Market Data"])
async def test_market_data(
    diagnostic_key: str = Header(
        default="",
        alias="X-Argentai-Diagnostic-Key",
    ),
):
    """Fetch a small, fixed EUR/USD sample from Twelve Data."""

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

    ingestion = getattr(
        app.state,
        "market_data_ingestion",
        None,
    )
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
