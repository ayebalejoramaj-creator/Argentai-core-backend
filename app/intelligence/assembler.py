
from datetime import UTC, datetime

from app.intelligence.context import (
    EvidenceStatus,
    EvidenceType,
    IntelligenceContext,
    IntelligenceEvidence,
)
from app.knowledge.models import KnowledgeDocument
from app.market_data.providers import MarketCandle, MarketQuote
from app.news.providers import EconomicEventData, NewsArticleData


class IntelligenceEvidenceAssembler:
    """Converts incoming information into traceable evidence."""

    def assemble(
        self,
        instruments: list[str],
        articles: list[NewsArticleData],
        events: list[EconomicEventData],
        candles: list[MarketCandle],
        quotes: list[MarketQuote],
        knowledge_documents: list[KnowledgeDocument] | None = None,
    ) -> IntelligenceContext:
        evidence: list[IntelligenceEvidence] = []
        now = datetime.now(UTC)

        for article in articles:
            evidence.append(
                IntelligenceEvidence(
                    evidence_type=EvidenceType.NEWS,
                    source=article.provider,
                    source_reference=article.external_id or article.url,
                    observed_at=article.received_at or now,
                    published_at=article.published_at,
                    status=EvidenceStatus.UNVERIFIED,
                    content=(
                        f"Headline: {article.headline}\n"
                        f"Summary: {article.summary or 'Not provided'}\n"
                        f"Category: {article.category}\n"
                        f"URL: {article.url or 'Not provided'}"
                    ),
                )
            )

        for event in events:
            revision_details = (
                f"Revised previous: "
                f"{event.revised_previous_value}\n"
                f"Revision published at: "
                f"{event.revision_published_at.isoformat()}\n"
                if event.revised_previous_value is not None
                and event.revision_published_at is not None
                else "Revision: Not reported\n"
            )

            evidence.append(
                IntelligenceEvidence(
                    evidence_type=EvidenceType.ECONOMIC_EVENT,
                    source=event.provider,
                    source_reference=event.external_id or event.source_url,
                    observed_at=event.received_at or now,
                    published_at=event.published_at,
                    status=EvidenceStatus.UNVERIFIED,
                    content=(
                        f"Event: {event.event_name}\n"
                        f"Country: {event.country_code or 'Unknown'}\n"
                        f"Currency: {event.currency or 'Unknown'}\n"
                        f"Scheduled: {event.scheduled_at.isoformat()}\n"
                        f"Actual: {event.actual_value or 'Pending'}\n"
                        f"Forecast: {event.forecast_value or 'Unavailable'}\n"
                        f"Previous: {event.previous_value or 'Unavailable'}\n"
                        f"{revision_details}"
                        f"Impact: {event.impact_level or 'Unknown'}\n"
                        f"Source URL: {event.source_url or 'Not provided'}"
                    ),
                )
            )

        for candle in candles:
            evidence.append(
                IntelligenceEvidence(
                    evidence_type=EvidenceType.MARKET_CANDLE,
                    source="market_data_provider",
                    source_reference=None,
                    observed_at=candle.timestamp,
                    published_at=None,
                    status=EvidenceStatus.UNVERIFIED,
                    content=(
                        f"Instrument: {candle.instrument}\n"
                        f"Timeframe: {candle.timeframe}\n"
                        f"Open: {candle.open}\n"
                        f"High: {candle.high}\n"
                        f"Low: {candle.low}\n"
                        f"Close: {candle.close}\n"
                        f"Volume: {candle.volume}"
                    ),
                    instruments=(candle.instrument,),
                )
            )

        for quote in quotes:
            evidence.append(
                IntelligenceEvidence(
                    evidence_type=EvidenceType.MARKET_QUOTE,
                    source="market_data_provider",
                    source_reference=None,
                    observed_at=quote.timestamp,
                    published_at=None,
                    status=EvidenceStatus.UNVERIFIED,
                    content=(
                        f"Instrument: {quote.instrument}\n"
                        f"Bid: {quote.bid}\n"
                        f"Ask: {quote.ask}"
                    ),
                    instruments=(quote.instrument,),
                )
            )

        status_mapping = {
            "UNVERIFIED": EvidenceStatus.UNVERIFIED,
            "VERIFIED": EvidenceStatus.VERIFIED,
            "DISPUTED": EvidenceStatus.DISPUTED,
            "RETRACTED": EvidenceStatus.RETRACTED,
        }

        for document in knowledge_documents or []:
            evidence.append(
                IntelligenceEvidence(
                    evidence_type=EvidenceType.KNOWLEDGE_REFERENCE,
                    source=document.source_name,
                    source_reference=document.source_reference,
                    observed_at=now,
                    published_at=document.published_at,
                    status=status_mapping.get(
                        document.verification_status.upper(),
                        EvidenceStatus.UNVERIFIED,
                    ),
                    content=(
                        f"Title: {document.title}\n"
                        f"Category: {document.category}\n"
                        f"Document type: {document.document_type}\n"
                        f"Summary: {document.summary or 'Not provided'}\n"
                        f"Author: {document.author or 'Unknown'}\n"
                        f"Version: {document.version or 'Not specified'}\n"
                        f"Content: {document.content}"
                    ),
                )
            )

        return IntelligenceContext(
            created_at=now,
            instruments=tuple(instruments),
            evidence=tuple(evidence),
        )
