
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from app.intelligence.context import (
    EvidenceStatus,
    EvidenceType,
    IntelligenceContext,
    IntelligenceEvidence,
)
from app.intelligence.freshness import EvidenceFreshnessService
from app.intelligence.prioritization import (
    IntelligencePrioritizationService,
)
from app.intelligence.processor import IntelligenceProcessor
from app.intelligence.quality import EvidenceQualityService
from app.intelligence.relevance import EvidenceRelevanceFilter
from app.market_data.providers import MarketCandle
from app.news.providers import NewsArticleData


@pytest.fixture
def now():
    return datetime.now(UTC)


@pytest.fixture
def evidence_factory(now):
    def create(
        evidence_type=EvidenceType.NEWS,
        status=EvidenceStatus.UNVERIFIED,
        observed_at=None,
        published_at=None,
        instruments=(),
    ):
        return IntelligenceEvidence(
            evidence_type=evidence_type,
            source="test_provider",
            source_reference="test_reference",
            observed_at=observed_at or now,
            published_at=published_at,
            status=status,
            content="Test intelligence evidence",
            instruments=instruments,
        )

    return create


def test_evidence_requires_timezone_aware_timestamps(now):
    with pytest.raises(ValueError):
        IntelligenceEvidence(
            evidence_type=EvidenceType.NEWS,
            source="test",
            source_reference=None,
            observed_at=now.replace(tzinfo=None),
            published_at=None,
            status=EvidenceStatus.UNVERIFIED,
            content="Test evidence",
        )


def test_fresh_quote_is_not_stale(evidence_factory, now):
    evidence = evidence_factory(
        evidence_type=EvidenceType.MARKET_QUOTE,
    )

    result = EvidenceFreshnessService().assess(
        evidence,
        now=now,
    )

    assert result.is_fresh is True


def test_old_quote_is_stale(evidence_factory, now):
    evidence = evidence_factory(
        evidence_type=EvidenceType.MARKET_QUOTE,
        observed_at=now - timedelta(minutes=5),
    )

    result = EvidenceFreshnessService().assess(
        evidence,
        now=now,
    )

    assert result.is_fresh is False


def test_future_evidence_is_not_fresh(evidence_factory, now):
    evidence = evidence_factory(
        observed_at=now + timedelta(minutes=5),
    )

    result = EvidenceFreshnessService().assess(
        evidence,
        now=now,
    )

    assert result.is_fresh is False


def test_relevance_includes_matching_instrument(
    evidence_factory,
    now,
):
    evidence = evidence_factory(
        evidence_type=EvidenceType.MARKET_CANDLE,
        instruments=("EURUSD",),
    )

    context = IntelligenceContext(
        created_at=now,
        instruments=("EURUSD",),
        evidence=(evidence,),
    )

    result = EvidenceRelevanceFilter().filter_for_instrument(
        context,
        "EURUSD",
    )

    assert evidence in result


def test_relevance_includes_general_news(
    evidence_factory,
    now,
):
    evidence = evidence_factory(
        evidence_type=EvidenceType.NEWS,
    )

    context = IntelligenceContext(
        created_at=now,
        instruments=("EURUSD",),
        evidence=(evidence,),
    )

    result = EvidenceRelevanceFilter().filter_for_instrument(
        context,
        "EURUSD",
    )

    assert evidence in result


def test_relevance_rejects_unrelated_market_data(
    evidence_factory,
    now,
):
    evidence = evidence_factory(
        evidence_type=EvidenceType.MARKET_CANDLE,
        instruments=("GBPUSD",),
    )

    context = IntelligenceContext(
        created_at=now,
        instruments=("EURUSD",),
        evidence=(evidence,),
    )

    result = EvidenceRelevanceFilter().filter_for_instrument(
        context,
        "EURUSD",
    )

    assert evidence not in result


def test_quality_scores_respect_verification_status(
    evidence_factory,
):
    service = EvidenceQualityService()

    verified = service.assess(
        evidence_factory(status=EvidenceStatus.VERIFIED)
    )
    unverified = service.assess(
        evidence_factory(status=EvidenceStatus.UNVERIFIED)
    )
    disputed = service.assess(
        evidence_factory(status=EvidenceStatus.DISPUTED)
    )
    retracted = service.assess(
        evidence_factory(status=EvidenceStatus.RETRACTED)
    )

    assert verified.verification_score == 1.0
    assert unverified.verification_score == 0.5
    assert disputed.verification_score == 0.2
    assert retracted.verification_score == 0.0


def test_retracted_evidence_has_zero_quality(
    evidence_factory,
):
    assessment = EvidenceQualityService().assess(
        evidence_factory(status=EvidenceStatus.RETRACTED)
    )

    assert assessment.quality_score == 0.0


def test_prioritization_returns_ranked_evidence(
    evidence_factory,
    now,
):
    recent_quote = evidence_factory(
        evidence_type=EvidenceType.MARKET_QUOTE,
    )
    old_news = evidence_factory(
        evidence_type=EvidenceType.NEWS,
        observed_at=now - timedelta(hours=12),
    )

    context = IntelligenceContext(
        created_at=now,
        instruments=("EURUSD",),
        evidence=(old_news, recent_quote),
    )

    ranked = IntelligencePrioritizationService().rank(context)

    assert len(ranked) == 2
    assert ranked[0].evidence == recent_quote
    assert ranked[0].priority_score >= ranked[1].priority_score


def test_processor_separates_evidence_by_instrument(now):
    processor = IntelligenceProcessor()

    article = NewsArticleData(
        provider="test_news",
        external_id="news-001",
        headline="Central bank policy update",
        summary="A test economic news summary.",
        url="https://example.com/news-001",
        published_at=now,
        category="forex",
    )

    eurusd_candle = MarketCandle(
        instrument="EURUSD",
        timeframe="H1",
        timestamp=now,
        open=Decimal("1.1000"),
        high=Decimal("1.1050"),
        low=Decimal("1.0980"),
        close=Decimal("1.1030"),
    )

    gbpusd_candle = MarketCandle(
        instrument="GBPUSD",
        timeframe="H1",
        timestamp=now,
        open=Decimal("1.2500"),
        high=Decimal("1.2550"),
        low=Decimal("1.2480"),
        close=Decimal("1.2530"),
    )

    result = processor.process(
        instruments=["EURUSD", "GBPUSD"],
        articles=[article],
        events=[],
        candles=[eurusd_candle, gbpusd_candle],
        quotes=[],
    )

    assert len(result.instruments) == 2

    eurusd_result = result.instruments[0]
    gbpusd_result = result.instruments[1]

    assert eurusd_result.instrument == "EURUSD"
    assert gbpusd_result.instrument == "GBPUSD"

    eurusd_types = {
        item.evidence.evidence_type
        for item in eurusd_result.evidence
    }
    gbpusd_types = {
        item.evidence.evidence_type
        for item in gbpusd_result.evidence
    }

    assert EvidenceType.NEWS in eurusd_types
    assert EvidenceType.MARKET_CANDLE in eurusd_types
    assert EvidenceType.NEWS in gbpusd_types
    assert EvidenceType.MARKET_CANDLE in gbpusd_types

    eurusd_candles = [
        item
        for item in eurusd_result.evidence
        if item.evidence.evidence_type == EvidenceType.MARKET_CANDLE
    ]
    gbpusd_candles = [
        item
        for item in gbpusd_result.evidence
        if item.evidence.evidence_type == EvidenceType.MARKET_CANDLE
    ]

    assert len(eurusd_candles) == 1
    assert len(gbpusd_candles) == 1

    assert "EURUSD" in eurusd_candles[0].evidence.content
    assert "GBPUSD" in gbpusd_candles[0].evidence.content


def test_processor_returns_quality_freshness_and_priority(now):
    processor = IntelligenceProcessor()

    article = NewsArticleData(
        provider="test_news",
        external_id="news-002",
        headline="Inflation report",
        summary="A test inflation report.",
        url=None,
        published_at=now,
        category="economic",
    )

    result = processor.process(
        instruments=["EURUSD"],
        articles=[article],
        events=[],
        candles=[],
        quotes=[],
    )

    processed = result.instruments[0].evidence[0]

    assert processed.evidence.evidence_type == EvidenceType.NEWS
    assert processed.freshness.is_fresh is True
    assert processed.quality.verification_score == 0.5
    assert 0 <= processed.quality.quality_score <= 1
    assert 0 <= processed.prioritization.priority_score <= 1
    assert processed.prioritization.reasons


def test_processor_includes_knowledge_documents(now):
    knowledge_service = MagicMock()

    document = SimpleNamespace(
        title="Candlestick Reference",
        category="technical_analysis",
        document_type="reference",
        summary="A verified candlestick reference.",
        author="Test Author",
        version="1.0",
        content="Reference content for candlestick patterns.",
        source_name="Test Knowledge Source",
        source_reference="https://example.com/reference",
        published_at=now,
        verification_status="VERIFIED",
    )

    knowledge_service.search_documents.return_value = [document]

    processor = IntelligenceProcessor(
        knowledge_service=knowledge_service,
    )

    result = processor.process(
        instruments=["EURUSD"],
        articles=[],
        events=[],
        candles=[],
        quotes=[],
    )

    knowledge_service.search_documents.assert_called_once_with(
        limit=100,
    )

    knowledge_evidence = [
        item
        for item in result.context.evidence
        if item.evidence_type == EvidenceType.KNOWLEDGE_REFERENCE
    ]

    assert len(knowledge_evidence) == 1
    assert knowledge_evidence[0].source == "Test Knowledge Source"
    assert knowledge_evidence[0].status == EvidenceStatus.VERIFIED
    assert "Candlestick Reference" in knowledge_evidence[0].content

    processed_knowledge = [
        item
        for item in result.instruments[0].evidence
        if item.evidence.evidence_type == EvidenceType.KNOWLEDGE_REFERENCE
    ]

    assert len(processed_knowledge) == 1
    assert processed_knowledge[0].quality.verification_score == 1.0


def test_processor_preserves_disputed_knowledge_status(now):
    knowledge_service = MagicMock()

    document = SimpleNamespace(
        title="Disputed Reference",
        category="technical_analysis",
        document_type="reference",
        summary=None,
        author=None,
        version=None,
        content="Reference with disputed information.",
        source_name="Test Knowledge Source",
        source_reference=None,
        published_at=None,
        verification_status="DISPUTED",
    )

    knowledge_service.search_documents.return_value = [document]

    processor = IntelligenceProcessor(
        knowledge_service=knowledge_service,
    )

    result = processor.process(
        instruments=["EURUSD"],
        articles=[],
        events=[],
        candles=[],
        quotes=[],
    )

    processed = result.instruments[0].evidence[0]

    assert processed.evidence.evidence_type == EvidenceType.KNOWLEDGE_REFERENCE
    assert processed.evidence.status == EvidenceStatus.DISPUTED
    assert processed.quality.verification_score == 0.2


def test_processor_rejects_empty_instruments():
    processor = IntelligenceProcessor()

    with pytest.raises(ValueError):
        processor.process(
            instruments=[],
            articles=[],
            events=[],
            candles=[],
            quotes=[],
        )
