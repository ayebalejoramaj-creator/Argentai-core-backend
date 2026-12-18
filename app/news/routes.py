
import logging
import os
import secrets
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Header, HTTPException, Request
from pydantic import BaseModel, Field

from app.db.session import get_session_factory
from app.news.service import NewsService
from app.news.storage import NewsStorageService

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/api/v1/economic-events",
    tags=["Economic Events"],
)


class EconomicEventCollectionRequest(BaseModel):
    provider_name: str = Field(
        default="showmytrades",
        min_length=1,
        max_length=100,
    )
    lookback_days: int = Field(default=1, ge=0, le=6)
    forward_days: int = Field(default=7, ge=1, le=30)


def verify_diagnostic_key(diagnostic_key: str) -> None:
    expected_key = os.getenv(
        "MARKET_DATA_DIAGNOSTIC_TOKEN",
        "",
    ).strip()

    if not expected_key:
        raise HTTPException(
            status_code=503,
            detail="Diagnostic access is not configured.",
        )

    if not diagnostic_key or not secrets.compare_digest(
        diagnostic_key,
        expected_key,
    ):
        raise HTTPException(
            status_code=401,
            detail="A valid diagnostic key is required.",
        )


@router.post("/collect")
async def collect_economic_events(
    request: Request,
    collection: EconomicEventCollectionRequest,
    diagnostic_key: str = Header(
        default="",
        alias="X-Argentai-Diagnostic-Key",
    ),
):
    """Collect calendar events and persist them in PostgreSQL."""

    verify_diagnostic_key(diagnostic_key)

    ingestion = getattr(
        request.app.state,
        "news_ingestion",
        None,
    )

    if ingestion is None:
        raise HTTPException(
            status_code=503,
            detail="Economic-event ingestion is unavailable.",
        )

    provider_name = collection.provider_name.strip().lower()

    if provider_name not in ingestion.registry.list_providers():
        raise HTTPException(
            status_code=404,
            detail="The requested economic-event provider is not registered.",
        )

    now = datetime.now(UTC)
    end = now + timedelta(
        days=collection.forward_days,
    )

    lookback = timedelta(days=collection.lookback_days)

    if provider_name == "showmytrades":
        lookback = min(
            lookback,
            timedelta(hours=5, minutes=55),
        )

    start = now - lookback

    try:
        session = get_session_factory()()
    except RuntimeError as exc:
        raise HTTPException(
            status_code=503,
            detail="Economic-event database storage is not configured.",
        ) from exc

    try:
        storage = NewsStorageService(session)
        service = NewsService(
            ingestion=ingestion,
            storage=storage,
        )

        saved_events = await service.collect_and_store_events(
            provider_name=provider_name,
            start=start,
            end=end,
        )

        session.commit()

    except Exception as exc:
        session.rollback()
        logger.exception(
            "Economic-event collection failed for provider %s.",
            provider_name,
        )
        raise HTTPException(
            status_code=502,
            detail=(
                "Economic-event collection or database "
                "persistence failed."
            ),
        ) from exc

    finally:
        session.close()

    return {
        "status": "success",
        "provider": provider_name,
        "requested_from": start.isoformat(),
        "requested_to": end.isoformat(),
        "effective_lookback_hours": lookback.total_seconds() / 3600,
        "saved_events": saved_events,
        "storage": "postgresql",
    }
.
