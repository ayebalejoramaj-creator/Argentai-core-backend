
from dataclasses import dataclass
from datetime import datetime, timezone

from app.intelligence.context import (
    EvidenceType,
    IntelligenceEvidence,
)


@dataclass(frozen=True)
class FreshnessAssessment:
    is_fresh: bool
    age_seconds: float
    reference_time: datetime
    reason: str


class EvidenceFreshnessService:
    """
    Assesses how recent intelligence evidence is.

    Freshness does not mean information is verified.
    """

    MAX_AGE_SECONDS = {
        EvidenceType.MARKET_QUOTE: 60,
        EvidenceType.MARKET_CANDLE: 86400,
        EvidenceType.NEWS: 86400,
        EvidenceType.ECONOMIC_EVENT: 604800,
        EvidenceType.KNOWLEDGE_REFERENCE: 31536000,
    }

    def assess(
        self,
        evidence: IntelligenceEvidence,
        now: datetime | None = None,
    ) -> FreshnessAssessment:

        current_time = now or datetime.now(timezone.utc)

        if current_time.tzinfo is None:
            raise ValueError(
                "Assessment time must include a timezone."
            )

        reference_time = (
            evidence.published_at or evidence.observed_at
        )

        age_seconds = (
            current_time - reference_time
        ).total_seconds()

        if age_seconds < 0:
            return FreshnessAssessment(
                is_fresh=False,
                age_seconds=age_seconds,
                reference_time=reference_time,
                reason="Evidence timestamp is in the future.",
            )

        maximum_age = self.MAX_AGE_SECONDS[
            evidence.evidence_type
        ]

        is_fresh = age_seconds <= maximum_age

        return FreshnessAssessment(
            is_fresh=is_fresh,
            age_seconds=age_seconds,
            reference_time=reference_time,
            reason=(
                "Evidence is within its freshness limit."
                if is_fresh
                else "Evidence exceeds its freshness limit."
            ),
        )
