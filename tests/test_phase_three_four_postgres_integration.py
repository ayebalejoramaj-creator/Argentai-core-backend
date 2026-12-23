import asyncio
import os
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from sqlalchemy import create_engine, select, text
from sqlalchemy.orm import Session

from app.intelligence.context import EvidenceType, SourceTrustStatus
from app.intelligence.processor import IntelligenceProcessor
from app.knowledge.models import KnowledgeDocument, KnowledgeSource
from app.knowledge.service import KnowledgeService
from app.market_data.ingestion import MarketDataIngestionService
from app.market_data.models import MarketDataRecord
from app.market_data.providers import MarketCandle, MarketDataProviderAdapter
from app.market_data.registry import MarketDataProviderRegistry
from app.market_data.service import MarketDataService
from app.market_data.storage import MarketDataStorageService
from app.news.ingestion import NewsIngestionService
from app.news.models import EconomicEvent, NewsArticle
from app.news.providers import (
    EconomicEventData,
    NewsArticleData,
    NewsProviderAdapter,
)
from app.news.registry import NewsProviderRegistry
from app.news.service import NewsService
from app.news.storage import NewsStorageService


@pytest.fixture
def db_session():
    database_url = os.environ.get("DATABASE_URL")
    if not database_url:
        pytest.fail("DATABASE_URL is required for PostgreSQL integration tests.")

    engine = create_engine(database_url, pool_pre_ping=True)
    with engine.begin() as connection:
        connection.execute(
            text(
                "TRUNCATE TABLE knowledge_documents, knowledge_sources, "
                "market_data_records, economic_events, news_articles "
                "RESTART IDENTITY CASCADE"
            )
        )

    with Session(engine) as session:
        yield session
        session.rollback()

    with engine.begin() as connection:
        connection.execute(
            text(
                "TRUNCATE TABLE knowledge_documents, knowledge_sources, "
                "market_data_records, economic_events, news_articles "
                "RESTART IDENTITY CASCADE"
            )
        )
    engine.dispose()


def test_phase_three_persisted_source_trust_flows_into_intelligence(
    db_session,
):
    now = datetime.now(UTC)
    knowledge = KnowledgeService(db_session)
    source = knowledge.create_source(
        name="Central Bank",
        source_type="OFFICIAL",
        reference="https://example.com/central-bank",
        trust_status="TRUSTED",
    )
    document = knowledge.create_document(
        title="Policy reference",
        category="monetary_policy",
        document_type="REFERENCE",
        content="Verified policy reference.",
        source_name=source.name,
        source_reference=source.reference,
        verification_status="VERIFIED",
        published_at=now,
    )
    db_session.commit()

    processor = IntelligenceProcessor(knowledge_service=knowledge)
    first = processor.process(
        instruments=["EURUSD"],
        articles=[],
        events=[],
        candles=[],
        quotes=[],
    )
    first_evidence = next(
        item
        for item in first.instruments[0].evidence
        if item.evidence.evidence_type == EvidenceType.KNOWLEDGE_REFERENCE
    )
    assert first_evidence.evidence.source_trust_status == SourceTrustStatus.TRUSTED
    assert first_evidence.evidence.status.value == "verified"
    assert first_evidence.quality.verification_score == 1.0

    knowledge.update_source_trust(source.id, "UNTRUSTED")
    db_session.commit()

    second = processor.process(
        instruments=["EURUSD"],
        articles=[],
        events=[],
        candles=[],
        quotes=[],
    )
    second_evidence = next(
        item
        for item in second.instruments[0].evidence
        if item.evidence.evidence_type == EvidenceType.KNOWLEDGE_REFERENCE
    )
    persisted_document = db_session.get(KnowledgeDocument, document.id)

    assert second_evidence.evidence.source_trust_status == SourceTrustStatus.UNTRUSTED
    assert second_evidence.evidence.status.value == "verified"
    assert second_evidence.quality.verification_score == 1.0
    assert persisted_document.verification_status == "VERIFIED"


class StubMarketProvider(MarketDataProviderAdapter):
    provider_name = "integration_feed"

    def __init__(self, candle):
        self.candle = candle

    async def fetch_candles(self, instrument, timeframe, start, end):
        return [self.candle]

    async def fetch_quote(self, instrument):
        return None


class StubCalendarProvider(NewsProviderAdapter):
    provider_name = "integration_calendar"

    def __init__(self, event):
        self.event = event

    async def fetch_news(self, start, end):
        return []

    async def fetch_economic_events(self, start, end):
        return [self.event]


def test_phase_four_market_data_ingestion_persists_and_deduplicates(
    db_session,
):
    now = datetime.now(UTC).replace(minute=0, second=0, microsecond=0)
    candle = MarketCandle(
        instrument="EURUSD",
        timeframe="1h",
        timestamp=now,
        open=Decimal("1.1000"),
        high=Decimal("1.1050"),
        low=Decimal("1.0950"),
        close=Decimal("1.1020"),
        source_reference="https://example.com/eurusd",
    )
    registry = MarketDataProviderRegistry()
    registry.register(StubMarketProvider(candle))
    ingestion = MarketDataIngestionService(registry)
    service = MarketDataService(
        ingestion=ingestion,
        storage=MarketDataStorageService(db_session),
    )
    start = now - timedelta(hours=1)
    end = now + timedelta(hours=1)

    first_saved = asyncio.run(
        service.collect_and_store_candles(
            provider_name="integration_feed",
            instrument="EURUSD",
            timeframe="1h",
            start=start,
            end=end,
        )
    )
    db_session.commit()
    second_saved = asyncio.run(
        service.collect_and_store_candles(
            provider_name="integration_feed",
            instrument="EURUSD",
            timeframe="1h",
            start=start,
            end=end,
        )
    )
    db_session.commit()

    records = db_session.scalars(
        select(MarketDataRecord).where(
            MarketDataRecord.provider == "integration_feed"
        )
    ).all()

    assert first_saved == 1
    assert second_saved == 0
    assert len(records) == 1
    assert records[0].instrument == "EURUSD"
    assert records[0].source_reference == "https://example.com/eurusd"
    assert records[0].received_at.tzinfo is not None


def test_phase_four_calendar_ingestion_persists_revisions_without_duplicates(
    db_session,
):
    now = datetime.now(UTC)
    first_event = EconomicEventData(
        provider="integration_calendar",
        external_id="us-cpi-2026-12",
        event_name="US CPI",
        country_code="US",
        currency="USD",
        scheduled_at=now + timedelta(days=1),
        forecast_value="3.0%",
        previous_value="2.9%",
        impact_level="high",
        source_url="https://example.com/calendar/us-cpi",
        received_at=now,
        source_confidence="official",
        schedule_status="scheduled",
        reference_period="November 2026",
    )
    registry = NewsProviderRegistry()
    registry.register(StubCalendarProvider(first_event))
    ingestion = NewsIngestionService(registry)
    service = NewsService(
        ingestion=ingestion,
        storage=NewsStorageService(db_session),
    )
    start = now - timedelta(hours=1)
    end = now + timedelta(days=2)

    first_saved = asyncio.run(
        service.collect_and_store_events(
            provider_name="integration_calendar",
            start=start,
            end=end,
        )
    )
    db_session.commit()

    revised_event = EconomicEventData(
        **{
            **first_event.__dict__,
            "actual_value": "3.1%",
            "revised_previous_value": "2.8%",
            "revision_published_at": now + timedelta(minutes=1),
            "received_at": now + timedelta(minutes=1),
            "schedule_status": "moved",
            "moved_from": now + timedelta(days=1, hours=1),
        }
    )
    registry.unregister("integration_calendar")
    registry.register(StubCalendarProvider(revised_event))

    second_saved = asyncio.run(
        service.collect_and_store_events(
            provider_name="integration_calendar",
            start=start,
            end=end,
        )
    )
    db_session.commit()

    records = db_session.scalars(
        select(EconomicEvent).where(
            EconomicEvent.provider == "integration_calendar"
        )
    ).all()

    assert first_saved == 1
    assert second_saved == 1
    assert len(records) == 1
    assert records[0].actual_value == "3.1%"
    assert records[0].revised_previous_value == "2.8%"
    assert records[0].revision_published_at is not None
    assert records[0].schedule_status == "moved"
    assert records[0].moved_from is not None
    assert records[0].source_confidence == "official"
    assert records[0].received_at is not None


class StubNewsProvider(NewsProviderAdapter):
    provider_name = "integration_news"

    def __init__(self, article):
        self.article = article

    async def fetch_news(self, start, end):
        return [self.article]

    async def fetch_economic_events(self, start, end):
        return []


def test_phase_four_news_ingestion_persists_updates_without_duplicates(
    db_session,
):
    now = datetime.now(UTC)
    first_article = NewsArticleData(
        provider="integration_news",
        external_id="market-news-001",
        headline="Central bank decision",
        summary="Initial report.",
        url="https://example.com/news/001",
        published_at=now,
        category="financial_markets",
        received_at=now,
    )
    registry = NewsProviderRegistry()
    registry.register(StubNewsProvider(first_article))
    ingestion = NewsIngestionService(registry)
    service = NewsService(
        ingestion=ingestion,
        storage=NewsStorageService(db_session),
    )
    start = now - timedelta(hours=1)
    end = now + timedelta(hours=1)

    first_saved = asyncio.run(
        service.collect_and_store_news(
            provider_name="integration_news",
            start=start,
            end=end,
        )
    )
    db_session.commit()

    revised_article = NewsArticleData(
        provider="integration_news",
        external_id="market-news-001",
        headline="Central bank decision - updated",
        summary="Updated report.",
        url="https://example.com/news/001",
        published_at=now + timedelta(minutes=1),
        category="financial_markets",
        received_at=now + timedelta(minutes=1),
    )
    registry.unregister("integration_news")
    registry.register(StubNewsProvider(revised_article))

    second_saved = asyncio.run(
        service.collect_and_store_news(
            provider_name="integration_news",
            start=start,
            end=end,
        )
    )
    db_session.commit()

    records = db_session.scalars(
        select(NewsArticle).where(
            NewsArticle.provider == "integration_news"
        )
    ).all()

    assert first_saved == 1
    assert second_saved == 1
    assert len(records) == 1
    assert records[0].headline == "Central bank decision - updated"
    assert records[0].summary == "Updated report."
    assert records[0].source_published_at is not None
    assert records[0].received_at is not None



def test_phase_four_news_collection_api_persists_to_postgresql(
    db_session,
    monkeypatch,
):
    from fastapi.testclient import TestClient
    from sqlalchemy.orm import Session

    from app.main import app

    now = datetime.now(UTC)
    article = NewsArticleData(
        provider="integration_news",
        external_id="api-news-001",
        headline="Central bank policy headline",
        summary="Collected through the protected API.",
        url="https://example.com/api-news-001",
        published_at=now,
        category="central_bank",
        received_at=now,
    )
    registry = NewsProviderRegistry()
    registry.register(StubNewsProvider(article))
    ingestion = NewsIngestionService(registry)

    monkeypatch.setenv("MARKET_DATA_DIAGNOSTIC_TOKEN", "test-diagnostic-key")
    monkeypatch.setattr(
        "app.main.create_news_ingestion_service",
        lambda: ingestion,
    )
    monkeypatch.setattr(
        "app.news.news_routes.get_session_factory",
        lambda: lambda: Session(db_session.get_bind()),
    )

    with TestClient(app) as client:
        response = client.post(
            "/api/v1/news/collect",
            headers={
                "X-Argentai-Diagnostic-Key": "test-diagnostic-key",
            },
            json={
                "provider_name": "integration_news",
                "lookback_hours": 24,
            },
        )

    db_session.expire_all()
    records = db_session.scalars(
        select(NewsArticle).where(
            NewsArticle.external_id == "api-news-001"
        )
    ).all()

    assert response.status_code == 200
    assert response.json()["saved_articles"] == 1
    assert len(records) == 1
    assert records[0].headline == "Central bank policy headline"
