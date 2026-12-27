from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.neon import AuthenticatedUser, require_argentai_owner
from app.db.session import get_db
from app.news.models import InformationStatus, NewsArticle, NewsCategory

router = APIRouter(prefix="/api/v1/assistant", tags=["Assistant"])


@router.get("/news")
def latest_news(
    limit: int = Query(default=20, ge=1, le=50),
    category: NewsCategory | None = None,
    status_filter: InformationStatus | None = None,
    search: str | None = Query(default=None, min_length=2, max_length=100),
    session: Session = Depends(get_db),
    user: AuthenticatedUser = Depends(require_argentai_owner),
):
    """Return filtered, sourced headlines already stored by Argentai."""
    del user
    statement = select(NewsArticle)
    if category is not None:
        statement = statement.where(NewsArticle.category == category)
    if status_filter is not None:
        statement = statement.where(NewsArticle.status == status_filter)
    if search:
        statement = statement.where(NewsArticle.headline.ilike(f"%{search.strip()}%"))

    articles = session.scalars(
        statement.order_by(
            NewsArticle.source_published_at.desc().nullslast(),
            NewsArticle.received_at.desc(),
        ).limit(limit)
    ).all()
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
                "image_url": article.image_url,
            }
            for article in articles
        ],
    }
