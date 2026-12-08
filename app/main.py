
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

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
