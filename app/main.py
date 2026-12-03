
from fastapi import FastAPI

app = FastAPI(
    title="Argentai",
    description=(
        "AI trading intelligence, market analysis, "
        "decision support and supervised trading platform."
    ),
    version="0.1.0",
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
            "market_data": "planned",
            "strategies": "planned",
            "risk_management": "planned",
            "trading_journal": "planned",
            "approvals": "planned",
            "monitoring": "planned",
        },
    }
