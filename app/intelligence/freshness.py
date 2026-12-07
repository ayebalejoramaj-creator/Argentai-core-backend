
from dataclasses import dataclass
from datetime import UTC, datetime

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
    delivery_delay_seconds: float | None = None


class EvidenceFreshnessService:
    """
    Assesses evidence age and, when available, delivery delay.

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
        current_time = now or datetime.now(UTC)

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

        received_at = getattr(evidence, "received_at", None)

        delivery_delay_seconds = None

        if received_at is not None:
            delivery_delay_seconds = (
                received_at - evidence.observed_at
            ).total_seconds()

        if age_seconds < 0:
            return FreshnessAssessment(
                is_fresh=False,
                age_seconds=age_seconds,
                reference_time=reference_time,
                reason="Evidence timestamp is in the future.",
                delivery_delay_seconds=delivery_delay_seconds,
            )

        maximum_age = self.MAX_AGE_SECONDS[
            evidence.evidence_type
        ]

        is_fresh = age_seconds <= maximum_age

        reason = (
            "Evidence is within its freshness limit."
            if is_fresh
            else "Evidence exceeds its freshness limit."
        )

        if (
            delivery_delay_seconds is not None
            and delivery_delay_seconds < 0
        ):
            reason += (
                " Receipt timestamp precedes observation timestamp."
            )

        return FreshnessAssessment(
            is_fresh=is_fresh,
            age_seconds=age_seconds,
            reference_time=reference_time,
            reason=reason,
            delivery_delay_seconds=delivery_delay_seconds,
        )
