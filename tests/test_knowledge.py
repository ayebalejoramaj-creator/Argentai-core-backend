
from unittest.mock import MagicMock
from uuid import uuid4

import pytest

from app.knowledge.models import KnowledgeDocument, KnowledgeSource
from app.knowledge.service import KnowledgeService


@pytest.fixture
def session():
    return MagicMock()


@pytest.fixture
def service(session):
    return KnowledgeService(session)


def test_create_source_persists_and_returns_source(service, session):
    source = service.create_source(
        name="Federal Reserve",
        source_type="CENTRAL_BANK",
        reference="https://www.federalreserve.gov",
        description="Official central bank source",
    )

    assert isinstance(source, KnowledgeSource)
    assert source.name == "Federal Reserve"
    assert source.source_type == "CENTRAL_BANK"
    assert source.reference == "https://www.federalreserve.gov"
    assert source.trust_status == "UNASSESSED"
    assert source.is_active is True
    session.add.assert_called_once_with(source)
    session.flush.assert_called_once()


def test_create_source_normalizes_values(service):
    source = service.create_source(
        name="  Federal Reserve  ",
        source_type="  central_bank  ",
        reference="  https://www.federalreserve.gov  ",
        trust_status="  trusted  ",
    )

    assert source.name == "Federal Reserve"
    assert source.source_type == "CENTRAL_BANK"
    assert source.reference == "https://www.federalreserve.gov"
    assert source.trust_status == "TRUSTED"


@pytest.mark.parametrize(
    ("name", "source_type", "reference"),
    [
        (" ", "CENTRAL_BANK", "https://example.com"),
        ("Example", " ", "https://example.com"),
        ("Example", "CENTRAL_BANK", " "),
    ],
)
def test_create_source_rejects_empty_required_fields(
    service,
    session,
    name,
    source_type,
    reference,
):
    with pytest.raises(ValueError):
        service.create_source(
            name=name,
            source_type=source_type,
            reference=reference,
        )

    session.add.assert_not_called()
    session.flush.assert_not_called()


@pytest.mark.parametrize(
    "trust_status",
    ["INVALID", "PENDING", "UNKNOWN"],
)
def test_create_source_rejects_invalid_trust_status(
    service,
    session,
    trust_status,
):
    with pytest.raises(ValueError, match="Invalid source trust status"):
        service.create_source(
            name="Example",
            source_type="CENTRAL_BANK",
            reference="https://example.com",
            trust_status=trust_status,
        )

    session.add.assert_not_called()


def test_create_document_persists_and_returns_document(service, session):
    document = service.create_document(
        title="Candlestick Patterns",
        category="TECHNICAL_ANALYSIS",
        document_type="REFERENCE",
        content="A bullish engulfing pattern...",
        source_name="Argentai Reference Library",
        summary="Common candlestick patterns",
    )

    assert isinstance(document, KnowledgeDocument)
    assert document.title == "Candlestick Patterns"
    assert document.category == "TECHNICAL_ANALYSIS"
    assert document.document_type == "REFERENCE"
    assert document.verification_status == "UNVERIFIED"
    assert document.is_active is True
    assert document.document_metadata == {}
    session.add.assert_called_once_with(document)
    session.flush.assert_called_once()


def test_create_document_preserves_optional_metadata(service):
    metadata = {"topic": "price_action", "version": 1}

    document = service.create_document(
        title="Market Structure",
        category="TECHNICAL_ANALYSIS",
        document_type="GUIDE",
        content="Market structure reference",
        source_name="Argentai",
        author="Research Team",
        version="1.0",
        verification_status="VERIFIED",
        document_metadata=metadata,
    )

    assert document.author == "Research Team"
    assert document.version == "1.0"
    assert document.verification_status == "VERIFIED"
    assert document.document_metadata == metadata


def test_get_document_returns_active_document(service, session):
    document = MagicMock(spec=KnowledgeDocument)
    session.scalar.return_value = document
    document_id = uuid4()

    result = service.get_document(document_id)

    assert result is document
    session.scalar.assert_called_once()


def test_get_document_returns_none_when_not_found(service, session):
    session.scalar.return_value = None

    result = service.get_document(uuid4())

    assert result is None


def test_get_source_returns_active_source(service, session):
    source = MagicMock(spec=KnowledgeSource)
    session.scalar.return_value = source
    source_id = uuid4()

    result = service.get_source(source_id)

    assert result is source
    session.scalar.assert_called_once()


def test_get_source_returns_none_when_not_found(service, session):
    session.scalar.return_value = None

    result = service.get_source(uuid4())

    assert result is None


def test_search_documents_returns_results(service, session):
    documents = [
        MagicMock(spec=KnowledgeDocument),
        MagicMock(spec=KnowledgeDocument),
    ]
    session.scalars.return_value.all.return_value = documents

    result = service.search_documents()

    assert result == documents
    session.scalars.assert_called_once()


def test_search_documents_accepts_filters(service, session):
    session.scalars.return_value.all.return_value = []

    result = service.search_documents(
        query="candlestick",
        category="TECHNICAL_ANALYSIS",
        document_type="REFERENCE",
        verification_status="VERIFIED",
        limit=10,
    )

    assert result == []
    session.scalars.assert_called_once()


@pytest.mark.parametrize("limit", [0, -1, 101])
def test_search_documents_rejects_invalid_limit(service, session, limit):
    with pytest.raises(ValueError, match="Limit must be between 1 and 100"):
        service.search_documents(limit=limit)

    session.scalars.assert_not_called()


def test_search_documents_accepts_maximum_limit(service, session):
    session.scalars.return_value.all.return_value = []

    result = service.search_documents(limit=100)

    assert result == []
    session.scalars.assert_called_once()


def test_update_document_verification(service, session):
    document = MagicMock(spec=KnowledgeDocument)
    session.scalar.return_value = document

    result = service.update_document_verification(
        uuid4(),
        "VERIFIED",
    )

    assert result is document
    assert document.verification_status == "VERIFIED"
    session.flush.assert_called_once()


def test_update_document_verification_rejects_invalid_status(
    service,
    session,
):
    with pytest.raises(ValueError, match="Invalid document verification status"):
        service.update_document_verification(
            uuid4(),
            "INVALID",
        )

    session.scalar.assert_not_called()


def test_update_document_verification_returns_none_when_missing(
    service,
    session,
):
    session.scalar.return_value = None

    result = service.update_document_verification(
        uuid4(),
        "VERIFIED",
    )

    assert result is None
    session.flush.assert_not_called()


def test_update_source_trust(service, session):
    source = MagicMock(spec=KnowledgeSource)
    session.scalar.return_value = source

    result = service.update_source_trust(
        uuid4(),
        "TRUSTED",
    )

    assert result is source
    assert source.trust_status == "TRUSTED"
    session.flush.assert_called_once()


def test_update_source_trust_normalizes_status(service, session):
    source = MagicMock(spec=KnowledgeSource)
    session.scalar.return_value = source

    result = service.update_source_trust(
        uuid4(),
        "  trusted  ",
    )

    assert result is source
    assert source.trust_status == "TRUSTED"


def test_update_source_trust_returns_none_when_missing(
    service,
    session,
):
    session.scalar.return_value = None

    result = service.update_source_trust(
        uuid4(),
        "TRUSTED",
    )

    assert result is None
    session.flush.assert_not_called()


def test_update_source_trust_rejects_empty_status(service, session):
    with pytest.raises(ValueError, match="cannot be empty"):
        service.update_source_trust(uuid4(), " ")

    session.scalar.assert_not_called()


@pytest.mark.parametrize(
    "trust_status",
    ["INVALID", "PENDING", "UNKNOWN"],
)
def test_update_source_trust_rejects_invalid_status(
    service,
    session,
    trust_status,
):
    with pytest.raises(ValueError, match="Invalid source trust status"):
        service.update_source_trust(
            uuid4(),
            trust_status,
        )

    session.scalar.assert_not_called()
