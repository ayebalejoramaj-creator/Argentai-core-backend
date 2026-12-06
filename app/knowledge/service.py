
import uuid

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.knowledge.models import KnowledgeDocument, KnowledgeSource


class KnowledgeService:
    """Stores, verifies, and retrieves knowledge and reference material."""

    VERIFICATION_STATUSES = {
        "UNVERIFIED",
        "VERIFIED",
        "DISPUTED",
        "RETRACTED",
    }

    SOURCE_TRUST_STATUSES = {
        "UNASSESSED",
        "TRUSTED",
        "CAUTION",
        "UNTRUSTED",
    }

    def __init__(self, session: Session) -> None:
        self.session = session

    @staticmethod
    def _validate_source_trust_status(trust_status: str) -> str:
        status = trust_status.strip().upper()

        if not status:
            raise ValueError("Source trust status cannot be empty.")

        if status not in KnowledgeService.SOURCE_TRUST_STATUSES:
            raise ValueError("Invalid source trust status.")

        return status

    def create_source(
        self,
        name: str,
        source_type: str,
        reference: str,
        description: str | None = None,
        trust_status: str = "UNASSESSED",
        source_metadata: dict | None = None,
    ) -> KnowledgeSource:
        status = self._validate_source_trust_status(trust_status)

        if not name.strip():
            raise ValueError("Source name cannot be empty.")

        if not source_type.strip():
            raise ValueError("Source type cannot be empty.")

        if not reference.strip():
            raise ValueError("Source reference cannot be empty.")

        source = KnowledgeSource(
            name=name.strip(),
            source_type=source_type.strip().upper(),
            reference=reference.strip(),
            description=description,
            trust_status=status,
            source_metadata=source_metadata or {},
            is_active=True,
        )

        self.session.add(source)
        self.session.flush()

        return source

    def get_source(
        self,
        source_id: uuid.UUID,
    ) -> KnowledgeSource | None:
        statement = select(KnowledgeSource).where(
            KnowledgeSource.id == source_id,
            KnowledgeSource.is_active.is_(True),
        )

        return self.session.scalar(statement)

    def search_sources(
        self,
        query: str | None = None,
        source_type: str | None = None,
        trust_status: str | None = None,
        limit: int = 20,
    ) -> list[KnowledgeSource]:
        if not 1 <= limit <= 100:
            raise ValueError("Limit must be between 1 and 100.")

        statement = select(KnowledgeSource).where(
            KnowledgeSource.is_active.is_(True)
        )

        if query and query.strip():
            search_term = f"%{query.strip()}%"
            statement = statement.where(
                or_(
                    KnowledgeSource.name.ilike(search_term),
                    KnowledgeSource.reference.ilike(search_term),
                    KnowledgeSource.description.ilike(search_term),
                )
            )

        if source_type:
            statement = statement.where(
                KnowledgeSource.source_type == source_type.upper()
            )

        if trust_status:
            status = self._validate_source_trust_status(trust_status)
            statement = statement.where(
                KnowledgeSource.trust_status == status
            )

        statement = statement.order_by(
            KnowledgeSource.updated_at.desc()
        ).limit(limit)

        return list(self.session.scalars(statement).all())

    def create_document(
        self,
        title: str,
        category: str,
        document_type: str,
        content: str,
        source_name: str,
        source_reference: str | None = None,
        summary: str | None = None,
        author: str | None = None,
        version: str | None = None,
        verification_status: str = "UNVERIFIED",
        document_metadata: dict | None = None,
        published_at=None,
    ) -> KnowledgeDocument:
        status = verification_status.upper()

        if status not in self.VERIFICATION_STATUSES:
            raise ValueError("Invalid document verification status.")

        document = KnowledgeDocument(
            title=title,
            category=category,
            document_type=document_type,
            content=content,
            source_name=source_name,
            source_reference=source_reference,
            summary=summary,
            author=author,
            version=version,
            verification_status=status,
            document_metadata=document_metadata or {},
            published_at=published_at,
            is_active=True,
        )

        self.session.add(document)
        self.session.flush()

        return document

    def get_document(
        self,
        document_id: uuid.UUID,
    ) -> KnowledgeDocument | None:
        statement = select(KnowledgeDocument).where(
            KnowledgeDocument.id == document_id,
            KnowledgeDocument.is_active.is_(True),
        )

        return self.session.scalar(statement)

    def update_document_verification(
        self,
        document_id: uuid.UUID,
        verification_status: str,
    ) -> KnowledgeDocument | None:
        status = verification_status.upper()

        if status not in self.VERIFICATION_STATUSES:
            raise ValueError("Invalid document verification status.")

        document = self.session.scalar(
            select(KnowledgeDocument).where(
                KnowledgeDocument.id == document_id
            )
        )

        if document is None:
            return None

        document.verification_status = status
        self.session.flush()

        return document

    def update_source_trust(
        self,
        source_id: uuid.UUID,
        trust_status: str,
    ) -> KnowledgeSource | None:
        status = self._validate_source_trust_status(trust_status)

        source = self.session.scalar(
            select(KnowledgeSource).where(
                KnowledgeSource.id == source_id
            )
        )

        if source is None:
            return None

        source.trust_status = status
        self.session.flush()

        return source

    def search_documents(
        self,
        query: str | None = None,
        category: str | None = None,
        document_type: str | None = None,
        verification_status: str | None = None,
        limit: int = 20,
    ) -> list[KnowledgeDocument]:
        if not 1 <= limit <= 100:
            raise ValueError("Limit must be between 1 and 100.")

        statement = select(KnowledgeDocument).where(
            KnowledgeDocument.is_active.is_(True)
        )

        if query and query.strip():
            search_term = f"%{query.strip()}%"
            statement = statement.where(
                or_(
                    KnowledgeDocument.title.ilike(search_term),
                    KnowledgeDocument.summary.ilike(search_term),
                    KnowledgeDocument.content.ilike(search_term),
                )
            )

        if category:
            statement = statement.where(
                KnowledgeDocument.category == category
            )

        if document_type:
            statement = statement.where(
                KnowledgeDocument.document_type == document_type
            )

        if verification_status:
            status = verification_status.upper()

            if status not in self.VERIFICATION_STATUSES:
                raise ValueError("Invalid document verification status.")

            statement = statement.where(
                KnowledgeDocument.verification_status == status
            )

        statement = statement.order_by(
            KnowledgeDocument.updated_at.desc()
        ).limit(limit)

        return list(self.session.scalars(statement).all())
