
from dataclasses import dataclass

from app.intelligence.context import (
    EvidenceStatus,
    IntelligenceEvidence,
)
from app.intelligence.freshness import EvidenceFreshnessService


@dataclass(frozen=True)
class EvidenceQualityAssessment:
    quality_score: float
    verification_score: float
    freshness_score: float
    status: str
    reasons: tuple[str, ...]


class EvidenceQualityService:
    """Assesses evidence verification and freshness."""

    VERIFICATION_SCORES = {
        EvidenceStatus.VERIFIED: 1.0,
        EvidenceStatus.UNVERIFIED: 0.5,
        EvidenceStatus.DISPUTED: 0.2,
        EvidenceStatus.RETRACTED: 0.0,
    }

    def __init__(self) -> None:
        self.freshness_service = EvidenceFreshnessService()

    def assess(
        self,
        evidence: IntelligenceEvidence,
    ) -> EvidenceQualityAssessment:

        status = evidence.status.value
        verification_score = self.VERIFICATION_SCORES[
            evidence.status
        ]

        freshness = self.freshness_service.assess(evidence)

        maximum_age = (
            self.freshness_service.MAX_AGE_SECONDS[
                evidence.evidence_type
            ]
        )

        if freshness.age_seconds < 0:
            freshness_score = 0.0
        else:
            freshness_score = max(
                0.0,
                1.0 - freshness.age_seconds / maximum_age,
            )

        if evidence.status == EvidenceStatus.RETRACTED:
            quality_score = 0.0
        else:
            quality_score = (
                verification_score * 0.7
                + freshness_score * 0.3
            )

        return EvidenceQualityAssessment(
            quality_score=round(quality_score, 4),
            verification_score=round(verification_score, 4),
            freshness_score=round(freshness_score, 4),
            status=status,
            reasons=(
                f"Verification status: {status}",
                freshness.reason,
            ),
        )
