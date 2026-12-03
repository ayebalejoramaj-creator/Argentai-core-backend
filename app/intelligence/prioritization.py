
from dataclasses import dataclass

from app.intelligence.context import (
    EvidenceType,
    IntelligenceContext,
    IntelligenceEvidence,
)
from app.intelligence.freshness import EvidenceFreshnessService


@dataclass(frozen=True)
class RankedEvidence:
    evidence: IntelligenceEvidence
    priority_score: float
    freshness_score: float
    reasons: tuple[str, ...]


class IntelligencePrioritizationService:
    """
    Ranks evidence by information type and freshness.

    Priority does not establish accuracy or predict market direction.
    """

    TYPE_WEIGHTS = {
        EvidenceType.MARKET_QUOTE: 1.0,
        EvidenceType.MARKET_CANDLE: 0.85,
        EvidenceType.NEWS: 0.9,
        EvidenceType.ECONOMIC_EVENT: 0.95,
        EvidenceType.KNOWLEDGE_REFERENCE: 0.6,
    }

    def __init__(self) -> None:
        self.freshness_service = EvidenceFreshnessService()

    def rank(
        self,
        context: IntelligenceContext,
    ) -> tuple[RankedEvidence, ...]:

        ranked = []

        for evidence in context.evidence:
            assessment = self.freshness_service.assess(evidence)

            maximum_age = (
                self.freshness_service.MAX_AGE_SECONDS[
                    evidence.evidence_type
                ]
            )

            if assessment.age_seconds < 0:
                freshness_score = 0.0
            else:
                freshness_score = max(
                    0.0,
                    1.0 - (
                        assessment.age_seconds / maximum_age
                    ),
                )

            type_weight = self.TYPE_WEIGHTS[
                evidence.evidence_type
            ]

            priority_score = (
                type_weight * 0.6
                + freshness_score * 0.4
            )

            reasons = [
                f"Evidence type: {evidence.evidence_type.value}",
                assessment.reason,
            ]

            if not assessment.is_fresh:
                reasons.append("Freshness penalty applied.")

            ranked.append(
                RankedEvidence(
                    evidence=evidence,
                    priority_score=round(priority_score, 4),
                    freshness_score=round(freshness_score, 4),
                    reasons=tuple(reasons),
                )
            )

        return tuple(
            sorted(
                ranked,
                key=lambda item: item.priority_score,
                reverse=True,
            )
        )
