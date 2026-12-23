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
    prefix="/api/v1/news",
    tags=["News"],
)


class NewsCollectionRequest(BaseModel):
    provider_name: str = Field(
        default="official_rss",
        min_length=1,
        max_length=100,
    )
    lookback_hours: int = Field(default=24, ge=1, le=168)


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
async def collect_news(
    request: Request,
    collection: NewsCollectionRequest,
    diagnostic_key: str = Header(
        default="",
        alias="X-Argentai-Diagnostic-Key",
    ),
):
    """Collect official news headlines and persist them in PostgreSQL."""

    verify_diagnostic_key(diagnostic_key)

    ingestion = getattr(
        request.app.state,
        "news_ingestion",
        None,
    )

    if ingestion is None:
        raise HTTPException(
            status_code=503,
            detail="News ingestion is unavailable.",
        )

    provider_name = collection.provider_name.strip().lower()

    if provider_name not in ingestion.registry.list_providers():
        raise HTTPException(
            status_code=404,
            detail="The requested news provider is not registered.",
        )

    end = datetime.now(UTC)
    start = end - timedelta(hours=collection.lookback_hours)

    try:
        session = get_session_factory()()
    except RuntimeError as exc:
        raise HTTPException(
            status_code=503,
            detail="News database storage is not configured.",
        ) from exc

    try:
        storage = NewsStorageService(session)
        service = NewsService(
            ingestion=ingestion,
            storage=storage,
        )

        saved_articles = await service.collect_and_store_news(
            provider_name=provider_name,
            start=start,
            end=end,
        )

        session.commit()

    except Exception as exc:
        session.rollback()
        logger.exception(
            "News collection failed for provider %s.",
            provider_name,
        )
        raise HTTPException(
            status_code=502,
            detail="News collection or database persistence failed.",
        ) from exc

    finally:
        session.close()

    return {
        "status": "success",
        "provider": provider_name,
        "requested_from": start.isoformat(),
        "requested_to": end.isoformat(),
        "saved_articles": saved_articles,
        "storage": "postgresql",
    }
