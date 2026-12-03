
from datetime import datetime, timedelta, timezone

import pytest

from app.intelligence.context import (
    EvidenceStatus,
    EvidenceType,
    IntelligenceContext,
    IntelligenceEvidence,
)
from app.intelligence.freshness import EvidenceFreshnessService
from app.intelligence.quality import EvidenceQualityService
from app.intelligence.relevance import EvidenceRelevanceFilter
from app.intelligence.prioritization import (
    IntelligencePrioritizationService,
)


@pytest.fixture
def now():
    return datetime.now(timezone.utc)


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
