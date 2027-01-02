"""Owner-authorized, read-only Twelve Data connectivity diagnostic."""

from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Request

from app.auth.neon import AuthenticatedUser, require_argentai_owner

router = APIRouter(
    prefix="/api/v1/diagnostics/market-data",
    tags=["Diagnostics"],
)


@router.get("/twelve-data")
async def diagnose_twelve_data(
    request: Request,
    _owner: AuthenticatedUser = Depends(require_argentai_owner),
):
    """Verify Twelve Data authentication and candle retrieval without writes."""

    ingestion = getattr(request.app.state, "market_data_ingestion", None)
    if ingestion is None:
        raise HTTPException(
            status_code=503,
            detail="Market-data ingestion service is unavailable.",
        )

    if "twelve_data" not in ingestion.registry.list_providers():
        raise HTTPException(
            status_code=503,
            detail="Twelve Data is not configured in this deployment.",
        )

    end = datetime.now(UTC)
    start = end - timedelta(days=7)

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
            detail={
                "status": "failed",
                "provider": "twelve_data",
                "error_type": type(exc).__name__,
                "message": "Twelve Data request failed; provider details withheld.",
            },
        ) from exc

    latest = candles[-1] if candles else None
    return {
        "status": "connected" if candles else "no_data",
        "provider": "twelve_data",
        "instrument": "EUR/USD",
        "timeframe": "1h",
        "read_only": True,
        "returned_candles": len(candles),
        "latest_candle_at": (
            latest.timestamp.isoformat() if latest is not None else None
        ),
        "received_at": (
            latest.received_at.isoformat() if latest is not None else None
        ),
    }
