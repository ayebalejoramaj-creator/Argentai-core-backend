
from app.intelligence.context import (
    IntelligenceContext,
    IntelligenceEvidence,
)


class EvidenceRelevanceFilter:
    """
    Filters evidence for requested instruments.

    General news and economic events remain available
    because they may have broader market implications.
    """

    GENERAL_EVIDENCE_TYPES = {
        "news",
        "economic_event",
        "knowledge_reference",
    }

    def filter_for_instrument(
        self,
        context: IntelligenceContext,
        instrument: str,
    ) -> tuple[IntelligenceEvidence, ...]:

        target = instrument.strip().upper()

        if not target:
            raise ValueError("Instrument cannot be empty.")

        relevant = []

        for item in context.evidence:
            linked_instruments = {
                value.upper()
                for value in item.instruments
            }

            if target in linked_instruments:
                relevant.append(item)
                continue

            if item.evidence_type.value in self.GENERAL_EVIDENCE_TYPES:
                relevant.append(item)

        return tuple(relevant)

    def filter_for_context(
        self,
        context: IntelligenceContext,
    ) -> dict[str, tuple[IntelligenceEvidence, ...]]:

        return {
            instrument: self.filter_for_instrument(
                context,
                instrument,
            )
            for instrument in context.instruments
        }
