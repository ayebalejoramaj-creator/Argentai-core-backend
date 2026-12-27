from datetime import UTC, datetime, timedelta
from decimal import Decimal

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import app.db.models  # noqa: F401
from app.assistant.evidence import (
    _requested_instruments,
    build_assistant_evidence_context,
)
from app.db.base import Base
from app.market_data.models import MarketDataRecord, MarketDataType
from app.news.models import InformationStatus, NewsArticle, NewsCategory


def test_evidence_context_uses_sourced_news_and_matching_market_data():
    engine = create_engine(
        "sqlite+pysqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    now = datetime.now(UTC)
    try:
        with factory() as session:
            session.add(
                NewsArticle(
                    provider="central-bank-feed",
                    external_id="news-1",
                    headline="Central bank holds policy rate",
                    summary="Verified source summary",
                    article_url="https://source.test/policy",
                    category=NewsCategory.CENTRAL_BANK,
                    status=InformationStatus.VERIFIED,
                    source_published_at=now - timedelta(minutes=10),
                    received_at=now - timedelta(minutes=8),
                )
            )
            for instrument in ("EUR/USD", "GBP/USD"):
                session.add(
                    MarketDataRecord(
                        provider="market-feed",
                        instrument=instrument,
                        data_type=MarketDataType.CANDLE,
                        timeframe="1h",
                        recorded_at=now - timedelta(hours=2),
                        received_at=now - timedelta(hours=1),
                        open_price=Decimal("1.10000"),
                        high_price=Decimal("1.10100"),
                        low_price=Decimal("1.09900"),
                        close_price=Decimal("1.10050"),
                        source_reference=f"market:{instrument}",
                    )
                )
            session.commit()

            context = build_assistant_evidence_context(
                session,
                "Analyze EUR/USD and explain the central bank news",
            )

        assert "Central bank holds policy rate" in context
        assert "status=verified" in context
        assert "central-bank-feed" in context
        assert "market:EUR/USD" in context
        assert "market:GBP/USD" not in context
        assert "not guaranteed live" in context
    finally:
        engine.dispose()


def test_evidence_context_explicitly_reports_missing_stored_evidence():
    engine = create_engine(
        "sqlite+pysqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    try:
        with factory() as session:
            context = build_assistant_evidence_context(
                session,
                "Analyze EUR/USD",
            )
        assert "No stored market, news" in context
    finally:
        engine.dispose()

def test_instrument_detection_ignores_ordinary_six_letter_words():
    assert _requested_instruments("What is the market signal?") == []
    assert _requested_instruments("Analyze USD/CNY, EURUSD and XAU/USD") == [
        "EUR/USD",
        "USD/CNY",
        "XAU/USD",
    ]
