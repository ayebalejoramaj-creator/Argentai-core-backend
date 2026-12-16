
from datetime import UTC, datetime

from app.intelligence.context import (
    EvidenceStatus,
    EvidenceType,
    IntelligenceContext,
    IntelligenceEvidence,
    SourceTrustStatus,
)
from app.knowledge.models import KnowledgeDocument, KnowledgeSource
from app.market_data.providers import MarketCandle, MarketQuote
from app.news.analysis import calculate_economic_surprise
from app.news.providers import EconomicEventData, NewsArticleData


class IntelligenceEvidenceAssembler:
    """Converts incoming information into traceable evidence."""

    @staticmethod
    def _resolve_source_trust(
        document: KnowledgeDocument,
        knowledge_sources: list[KnowledgeSource],
    ) -> SourceTrustStatus | None:
        matching_sources = [
            source
            for source in knowledge_sources
            if document.source_reference
            and source.reference == document.source_reference
        ]

        if len(matching_sources) != 1:
            matching_sources = [
                source
                for source in knowledge_sources
                if source.name.strip().casefold()
                == document.source_name.strip().casefold()
            ]

        if len(matching_sources) != 1:
            return None

        try:
            return SourceTrustStatus(
                matching_sources[0].trust_status.strip().upper()
            )
        except (AttributeError, ValueError):
            return None

    def assemble(
        self,
        instruments: list[str],
        articles: list[NewsArticleData],
        events: list[EconomicEventData],
        candles: list[MarketCandle],
        quotes: list[MarketQuote],
        knowledge_documents: list[KnowledgeDocument] | None = None,
        knowledge_sources: list[KnowledgeSource] | None = None,
    ) -> IntelligenceContext:
        evidence: list[IntelligenceEvidence] = []
        now = datetime.now(UTC)
        sources = knowledge_sources or []

        for article in articles:
            evidence.append(
                IntelligenceEvidence(
                    evidence_type=EvidenceType.NEWS,
                    source=article.provider,
                    source_reference=article.external_id or article.url,
                    observed_at=article.received_at or now,
                    published_at=article.published_at,
                    received_at=article.received_at,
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
            surprise = calculate_economic_surprise(
                event.actual_value,
                event.forecast_value,
            )

            revision_details = (
                f"Revised previous: "
                f"{event.revised_previous_value}\n"
                f"Revision published at: "
                f"{event.revision_published_at.isoformat()}\n"
                if event.revised_previous_value is not None
                and event.revision_published_at is not None
                else "Revision: Not reported\n"
            )

            surprise_details = (
                f"Numeric surprise difference: "
                f"{surprise.difference}\n"
                f"Numeric surprise percentage: "
                f"{surprise.percentage}\n"
                f"Numeric comparison: {surprise.direction}\n"
                if surprise.difference is not None
                else "Economic surprise: Insufficient actual/forecast data\n"
            )

            evidence.append(
                IntelligenceEvidence(
                    evidence_type=EvidenceType.ECONOMIC_EVENT,
                    source=event.provider,
                    source_reference=event.external_id or event.source_url,
                    observed_at=event.received_at or now,
                    published_at=event.published_at,
                    received_at=event.received_at,
                    status=EvidenceStatus.UNVERIFIED,
                    content=(
                        f"Event: {event.event_name}\n"
                        f"Country: {event.country_code or 'Unknown'}\n"
                        f"Currency: {event.currency or 'Unknown'}\n"
                        f"Scheduled: {event.scheduled_at.isoformat()}\n"
                        f"Actual: {event.actual_value or 'Pending'}\n"
                        f"Forecast: {event.forecast_value or 'Unavailable'}\n"
                        f"Previous: {event.previous_value or 'Unavailable'}\n"
                        f"{surprise_details}"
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
                    source=(
                        candle.provider_name or "unknown_market_data_provider"
                    ),
                    source_reference=candle.source_reference,
                    observed_at=candle.timestamp,
                    published_at=None,
                    received_at=candle.received_at,
                    status=EvidenceStatus.UNVERIFIED,
                    content=(
                        f"Instrument: {candle.instrument}\n"
                        f"Provider: {candle.provider_name or 'Unknown'}\n"
                        f"Timeframe: {candle.timeframe}\n"
                        f"Market timestamp: {candle.timestamp.isoformat()}\n"
                        f"Received at: {candle.received_at.isoformat()}\n"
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
                    source=(
                        quote.provider_name or "unknown_market_data_provider"
                    ),
                    source_reference=quote.source_reference,
                    observed_at=quote.timestamp,
                    published_at=None,
                    received_at=quote.received_at,
                    status=EvidenceStatus.UNVERIFIED,
                    content=(
                        f"Instrument: {quote.instrument}\n"
                        f"Provider: {quote.provider_name or 'Unknown'}\n"
                        f"Market timestamp: {quote.timestamp.isoformat()}\n"
                        f"Received at: {quote.received_at.isoformat()}\n"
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
                    source_trust_status=self._resolve_source_trust(
                        document,
                        sources,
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
