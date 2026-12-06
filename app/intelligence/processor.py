
from dataclasses import dataclass

from app.intelligence.assembler import (
    IntelligenceEvidenceAssembler,
)
from app.intelligence.context import (
    IntelligenceContext,
    IntelligenceEvidence,
)
from app.intelligence.freshness import (
    EvidenceFreshnessService,
    FreshnessAssessment,
)
from app.intelligence.prioritization import (
    IntelligencePrioritizationService,
    RankedEvidence,
)
from app.intelligence.quality import (
    EvidenceQualityAssessment,
    EvidenceQualityService,
)
from app.intelligence.relevance import (
    EvidenceRelevanceFilter,
)
from app.knowledge.service import KnowledgeService
from app.market_data.providers import (
    MarketCandle,
    MarketQuote,
)
from app.news.providers import (
    EconomicEventData,
    NewsArticleData,
)


@dataclass(frozen=True)
class ProcessedEvidence:
    evidence: IntelligenceEvidence
    prioritization: RankedEvidence
    freshness: FreshnessAssessment
    quality: EvidenceQualityAssessment


@dataclass(frozen=True)
class InstrumentIntelligenceResult:
    instrument: str
    evidence: tuple[ProcessedEvidence, ...]


@dataclass(frozen=True)
class IntelligenceProcessingResult:
    context: IntelligenceContext
    instruments: tuple[InstrumentIntelligenceResult, ...]


class IntelligenceProcessor:
    """
    Coordinates Argentai's evidence-processing components.

    This processor assesses and organizes evidence.
    It does not predict market direction or generate trades.
    """

    def __init__(
        self,
        assembler: IntelligenceEvidenceAssembler | None = None,
        relevance_filter: EvidenceRelevanceFilter | None = None,
        freshness_service: EvidenceFreshnessService | None = None,
        quality_service: EvidenceQualityService | None = None,
        prioritization_service: (
            IntelligencePrioritizationService | None
        ) = None,
        knowledge_service: KnowledgeService | None = None,
    ) -> None:
        self.assembler = (
            assembler
            if assembler is not None
            else IntelligenceEvidenceAssembler()
        )

        self.relevance_filter = (
            relevance_filter
            if relevance_filter is not None
            else EvidenceRelevanceFilter()
        )

        self.freshness_service = (
            freshness_service
            if freshness_service is not None
            else EvidenceFreshnessService()
        )

        self.quality_service = (
            quality_service
            if quality_service is not None
            else EvidenceQualityService()
        )

        self.prioritization_service = (
            prioritization_service
            if prioritization_service is not None
            else IntelligencePrioritizationService()
        )

        self.knowledge_service = knowledge_service

    def process(
        self,
        instruments: list[str],
        articles: list[NewsArticleData],
        events: list[EconomicEventData],
        candles: list[MarketCandle],
        quotes: list[MarketQuote],
    ) -> IntelligenceProcessingResult:
        if not instruments:
            raise ValueError(
                "At least one instrument must be provided."
            )

        if self.knowledge_service is None:
            context = self.assembler.assemble(
                instruments=instruments,
                articles=articles,
                events=events,
                candles=candles,
                quotes=quotes,
            )
        else:
            knowledge_documents = (
                self.knowledge_service.search_documents(
                    limit=100,
                )
            )

            knowledge_sources = (
                self.knowledge_service.search_sources(
                    limit=100,
                )
            )

            context = self.assembler.assemble(
                instruments=instruments,
                articles=articles,
                events=events,
                candles=candles,
                quotes=quotes,
                knowledge_documents=knowledge_documents,
                knowledge_sources=knowledge_sources,
            )

        relevant_evidence = (
            self.relevance_filter.filter_for_context(context)
        )

        instrument_results = []

        for instrument in instruments:
            evidence_items = relevant_evidence[instrument]

            instrument_context = IntelligenceContext(
                created_at=context.created_at,
                instruments=(instrument,),
                evidence=evidence_items,
            )

            ranked_evidence = (
                self.prioritization_service.rank(
                    instrument_context
                )
            )

            processed_evidence = tuple(
                ProcessedEvidence(
                    evidence=item.evidence,
                    prioritization=item,
                    freshness=self.freshness_service.assess(
                        item.evidence
                    ),
                    quality=self.quality_service.assess(
                        item.evidence
                    ),
                )
                for item in ranked_evidence
            )

            instrument_results.append(
                InstrumentIntelligenceResult(
                    instrument=instrument,
                    evidence=processed_evidence,
                )
            )

        return IntelligenceProcessingResult(
            context=context,
            instruments=tuple(instrument_results),
        )
