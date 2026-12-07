
from dataclasses import dataclass
from datetime import datetime
from enum import Enum


class EvidenceType(str, Enum):
    NEWS = "news"
    ECONOMIC_EVENT = "economic_event"
    MARKET_CANDLE = "market_candle"
    MARKET_QUOTE = "market_quote"
    KNOWLEDGE_REFERENCE = "knowledge_reference"


class EvidenceStatus(str, Enum):
    UNVERIFIED = "unverified"
    VERIFIED = "verified"
    DISPUTED = "disputed"
    RETRACTED = "retracted"


class SourceTrustStatus(str, Enum):
    UNASSESSED = "UNASSESSED"
    TRUSTED = "TRUSTED"
    CAUTION = "CAUTION"
    UNTRUSTED = "UNTRUSTED"


@dataclass(frozen=True)
class IntelligenceEvidence:
    """
    A traceable piece of information supplied to
    Argentai's intelligence processor.
    """

    evidence_type: EvidenceType
    source: str
    source_reference: str | None
    observed_at: datetime
    published_at: datetime | None
    status: EvidenceStatus
    content: str
    instruments: tuple[str, ...] = ()
    source_trust_status: SourceTrustStatus | None = None
    received_at: datetime | None = None

    def __post_init__(self) -> None:
        if not self.source.strip():
            raise ValueError("Evidence source cannot be empty.")

        if not self.content.strip():
            raise ValueError("Evidence content cannot be empty.")

        if self.observed_at.tzinfo is None:
            raise ValueError(
                "Observation timestamp must include a timezone."
            )

        if (
            self.published_at is not None
            and self.published_at.tzinfo is None
        ):
            raise ValueError(
                "Publication timestamp must include a timezone."
            )

        if (
            self.received_at is not None
            and self.received_at.tzinfo is None
        ):
            raise ValueError(
                "Receipt timestamp must include a timezone."
            )


@dataclass(frozen=True)
class IntelligenceContext:
    """
    Combined evidence prepared for Argentai's AI.
    """

    created_at: datetime
    instruments: tuple[str, ...]
    evidence: tuple[IntelligenceEvidence, ...]

    def __post_init__(self) -> None:
        if self.created_at.tzinfo is None:
            raise ValueError(
                "Context creation timestamp must include a timezone."
            )

    @property
    def verified_evidence(self) -> tuple[IntelligenceEvidence, ...]:
        return tuple(
            item
            for item in self.evidence
            if item.status == EvidenceStatus.VERIFIED
        )

    @property
    def unverified_evidence(self) -> tuple[IntelligenceEvidence, ...]:
        return tuple(
            item
            for item in self.evidence
            if item.status == EvidenceStatus.UNVERIFIED
        )
