
from dataclasses import dataclass

from app.intelligence.context import IntelligenceEvidence
from app.intelligence.freshness import EvidenceFreshnessService


@dataclass(frozen=True)
class EvidenceQualityAssessment:
    quality_score: float
    verification_score: float
    freshness_score: float
    status: str
    reasons: tuple[str, ...]


class EvidenceQualityService:
    """
    Assesses evidence quality using verification status
    and information freshness.

    A quality score is not proof that information is true.
    """

    VERIFICATION_SCORES = {
        "verified": 1.0,
        "unverified": 0.5,
        "conflicted": 0.2,
        "rejected": 0.0,
    }

    def __init__(self) -> None:
        self.freshness_service = EvidenceFreshnessService()

    def assess(
        self,
        evidence: IntelligenceEvidence,
    ) -> EvidenceQualityAssessment:

        status = str(evidence.status.value).lower()

        verification_score = self.VERIFICATION_SCORES.get(
            status,
            0.25,
        )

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

        quality_score = (
            verification_score * 0.7
            + freshness_score * 0.3
        )

        reasons = [
            f"Verification status: {status}",
            freshness.reason,
        ]

        if status not in self.VERIFICATION_SCORES:
            reasons.append(
                "Unrecognised verification status; conservative score applied."
            )

        return EvidenceQualityAssessment(
            quality_score=round(quality_score, 4),
            verification_score=round(verification_score, 4),
            freshness_score=round(freshness_score, 4),
            status=status,
            reasons=tuple(reasons),
        )
