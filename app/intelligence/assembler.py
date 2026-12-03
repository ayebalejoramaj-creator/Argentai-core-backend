
from datetime import datetime, timezone

from app.intelligence.context import (
    EvidenceStatus,
    EvidenceType,
    IntelligenceContext,
    IntelligenceEvidence,
)
from app.market_data.providers import (
    MarketCandle,
    MarketQuote,
)
from app.news.providers import (
    EconomicEventData,
    NewsArticleData,
)


class IntelligenceEvidenceAssembler:
    """
    Converts information from different pipelines
    into a unified, traceable intelligence context.
    """

    def assemble(
        self,
        instruments: list[str],
        articles: list[NewsArticleData],
        events: list[EconomicEventData],
        candles: list[MarketCandle],
        quotes: list[MarketQuote],
    ) -> IntelligenceContext:

        evidence: list[IntelligenceEvidence] = []

        now = datetime.now(timezone.utc)

        for article in articles:
            evidence.append(
                IntelligenceEvidence(
                    evidence_type=EvidenceType.NEWS,
                    source=article.provider,
                    source_reference=article.external_id or article.url,
                    observed_at=now,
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
            evidence.append(
                IntelligenceEvidence(
                    evidence_type=EvidenceType.ECONOMIC_EVENT,
                    source=event.provider,
                    source_reference=event.external_id,
                    observed_at=now,
                    published_at=event.scheduled_at,
                    status=EvidenceStatus.UNVERIFIED,
                    content=(
                        f"Event: {event.event_name}\n"
                        f"Country: {event.country_code or 'Unknown'}\n"
                        f"Currency: {event.currency or 'Unknown'}\n"
                        f"Scheduled: {event.scheduled_at.isoformat()}\n"
                        f"Actual: {event.actual_value or 'Pending'}\n"
                        f"Forecast: {event.forecast_value or 'Unavailable'}\n"
                        f"Previous: {event.previous_value or 'Unavailable'}\n"
                        f"Impact: {event.impact_level or 'Unknown'}"
                    ),
                    instruments=tuple(instruments),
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

        return IntelligenceContext(
            created_at=now,
            instruments=tuple(instruments),
            evidence=tuple(evidence),
        )
