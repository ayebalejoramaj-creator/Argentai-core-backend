from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select

from app.auth.neon import AuthenticatedUser, require_argentai_owner
from app.db.session import get_session_factory
from app.news.models import NewsArticle

router = APIRouter(prefix="/api/v1/assistant", tags=["Assistant"])


@router.get("/news")
async def latest_news(
    limit: int = Query(default=20, ge=1, le=50),
    user: AuthenticatedUser = Depends(require_argentai_owner),
):
    """Return stored, sourced headlines to the authenticated Argentai owner."""
    del user
    try:
        session = get_session_factory()()
    except RuntimeError as exc:
        raise HTTPException(
            status_code=503,
            detail="News storage is not configured.",
        ) from exc

    try:
        statement = (
            select(NewsArticle)
            .order_by(
                NewsArticle.source_published_at.desc().nullslast(),
                NewsArticle.received_at.desc(),
            )
            .limit(limit)
        )
        articles = session.scalars(statement).all()
        return {
            "status": "success",
            "count": len(articles),
            "headlines": [
                {
                    "id": article.id,
                    "headline": article.headline,
                    "summary": article.summary,
                    "source": article.provider,
                    "category": article.category.value,
                    "status": article.status.value,
                    "published_at": (
                        article.source_published_at.isoformat()
                        if article.source_published_at
                        else None
                    ),
                    "received_at": article.received_at.isoformat(),
                    "url": article.article_url,
                }
                for article in articles
            ],
        }
    finally:
        session.close()
