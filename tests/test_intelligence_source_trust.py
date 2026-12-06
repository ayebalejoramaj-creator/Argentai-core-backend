
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from app.intelligence.context import (
    EvidenceStatus,
    EvidenceType,
    SourceTrustStatus,
)
from app.intelligence.processor import IntelligenceProcessor
from app.intelligence.quality import EvidenceQualityService


@pytest.mark.parametrize(
    ("trust_status", "expected_status"),
    [
        ("TRUSTED", SourceTrustStatus.TRUSTED),
        ("CAUTION", SourceTrustStatus.CAUTION),
        ("UNTRUSTED", SourceTrustStatus.UNTRUSTED),
        ("UNASSESSED", SourceTrustStatus.UNASSESSED),
    ],
)
def test_processor_attaches_registered_source_trust(
    trust_status,
    expected_status,
):
    now = datetime.now(UTC)

    document = SimpleNamespace(
        title="Central Bank Reference",
        category="monetary_policy",
        document_type="reference",
        summary="Official policy reference.",
        author=None,
        version="1.0",
        content="Reference content.",
        source_name="Central Bank",
        source_reference="https://example.com/central-bank",
        published_at=now,
        verification_status="VERIFIED",
    )

    source = SimpleNamespace(
        name="Central Bank",
        reference="https://example.com/central-bank",
        trust_status=trust_status,
    )

    knowledge_service = MagicMock()
    knowledge_service.search_documents.return_value = [document]
    knowledge_service.search_sources.return_value = [source]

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
    knowledge_service.search_sources.assert_called_once_with(
        limit=100,
    )

    knowledge_evidence = [
        item
        for item in result.context.evidence
        if item.evidence_type == EvidenceType.KNOWLEDGE_REFERENCE
    ]

    assert len(knowledge_evidence) == 1
    evidence = knowledge_evidence[0]

    assert evidence.source_trust_status == expected_status
    assert evidence.status == EvidenceStatus.VERIFIED


@pytest.mark.parametrize(
    "trust_status",
    [
        SourceTrustStatus.TRUSTED,
        SourceTrustStatus.CAUTION,
        SourceTrustStatus.UNTRUSTED,
        SourceTrustStatus.UNASSESSED,
    ],
)
def test_source_trust_does_not_change_verification_quality(
    trust_status,
):
    now = datetime.now(UTC)

    evidence = SimpleNamespace(
        evidence_type=EvidenceType.KNOWLEDGE_REFERENCE,
        source="Central Bank",
        source_reference="https://example.com/central-bank",
        observed_at=now,
        published_at=now,
        status=EvidenceStatus.VERIFIED,
        content="Official policy reference.",
        instruments=(),
        source_trust_status=trust_status,
    )

    assessment = EvidenceQualityService().assess(evidence)

    assert assessment.verification_score == 1.0
    assert assessment.status == EvidenceStatus.VERIFIED.value
