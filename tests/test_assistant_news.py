from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import app.db.models  # noqa: F401
from app.auth.neon import AuthenticatedUser, require_argentai_owner
from app.db.base import Base
from app.db.session import get_db
from app.main import app
from app.news.models import InformationStatus, NewsArticle, NewsCategory


@pytest.fixture
def news_client():
    engine = create_engine(
        "sqlite+pysqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    def override_get_db():
        with factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[require_argentai_owner] = lambda: AuthenticatedUser(
        id="owner-test",
        email="owner@example.test",
    )
    with TestClient(app) as client:
        yield client, factory
    app.dependency_overrides.clear()
    engine.dispose()


def test_news_endpoint_filters_and_preserves_source_provenance(news_client):
    client, factory = news_client
    with factory() as session:
        session.add_all(
            [
                NewsArticle(
                    provider="central-bank-feed",
                    external_id="item-1",
                    headline="Central bank rate decision",
                    summary="Published decision summary",
                    article_url="https://source.test/rate",
                    image_url="https://images.source.test/rate.jpg",
                    category=NewsCategory.CENTRAL_BANK,
                    status=InformationStatus.VERIFIED,
                    source_published_at=datetime(2026, 12, 27, tzinfo=UTC),
                    received_at=datetime(2026, 12, 27, 1, tzinfo=UTC),
                ),
                NewsArticle(
                    provider="market-feed",
                    external_id="item-2",
                    headline="Equity market closes higher",
                    article_url="https://source.test/equity",
                    category=NewsCategory.FINANCIAL_MARKETS,
                    status=InformationStatus.UNVERIFIED,
                    received_at=datetime(2026, 12, 27, 2, tzinfo=UTC),
                ),
            ]
        )
        session.commit()

    response = client.get(
        "/api/v1/assistant/news?category=central_bank&status_filter=verified&search=rate"
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["count"] == 1
    headline = payload["headlines"][0]
    assert headline["headline"] == "Central bank rate decision"
    assert headline["source"] == "central-bank-feed"
    assert headline["status"] == "verified"
    assert headline["url"] == "https://source.test/rate"
    assert headline["image_url"] == "https://images.source.test/rate.jpg"
    assert headline["published_at"] is not None
    assert headline["received_at"] is not None
