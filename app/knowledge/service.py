
import uuid

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.knowledge.models import KnowledgeDocument, KnowledgeSource


class KnowledgeService:
    """Stores and retrieves verified knowledge and reference material."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def create_source(
        self,
        name: str,
        source_type: str,
        reference: str,
        description: str | None = None,
        trust_status: str = "UNASSESSED",
        source_metadata: dict | None = None,
    ) -> KnowledgeSource:
        source = KnowledgeSource(
            name=name,
            source_type=source_type,
            reference=reference,
            description=description,
            trust_status=trust_status,
            source_metadata=source_metadata or {},
            is_active=True,
        )

        self.session.add(source)
        self.session.flush()

        return source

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
            verification_status=verification_status,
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

        if query:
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
            statement = statement.where(
                KnowledgeDocument.verification_status
                == verification_status
            )

        statement = statement.order_by(
            KnowledgeDocument.updated_at.desc()
        ).limit(limit)

        return list(self.session.scalars(statement).all())
