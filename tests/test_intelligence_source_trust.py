
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import MagicMock

from app.intelligence.context import (
    EvidenceType,
    SourceTrustStatus,
)
from app.intelligence.processor import IntelligenceProcessor


def test_processor_attaches_registered_source_trust():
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
        trust_status="TRUSTED",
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
    assert (
        knowledge_evidence[0].source_trust_status
        == SourceTrustStatus.TRUSTED
    )
