import re
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.intelligence.context import (
    EvidenceStatus,
    EvidenceType,
    IntelligenceContext,
    IntelligenceEvidence,
    SourceTrustStatus,
)
from app.intelligence.prioritization import (
    IntelligencePrioritizationService,
)
from app.intelligence.quality import (
    EvidenceQualityService,
)
from app.intelligence.relevance import (
    EvidenceRelevanceFilter,
)
from app.knowledge.service import (
    KnowledgeService,
)
from app.market_data.models import (
    MarketDataRecord,
    MarketDataType,
)
from app.news.models import (
    EconomicEvent,
    InformationStatus,
    NewsArticle,
)

MAX_EVIDENCE_ITEMS = 12
MAX_EVIDENCE_ITEM_CHARACTERS = 700
MAX_EVIDENCE_CONTEXT_CHARACTERS = 10_000
KNOWN_INSTRUMENT_CODES = {
    "AUD", "BTC", "CAD", "CHF", "CNY", "ETH", "EUR", "GBP",
    "JPY", "NZD", "USD", "XAG", "XAU",
}

STATUS_MAP = {
    InformationStatus.UNVERIFIED: EvidenceStatus.UNVERIFIED,
    InformationStatus.VERIFIED: EvidenceStatus.VERIFIED,
    InformationStatus.DISPUTED: EvidenceStatus.DISPUTED,
    InformationStatus.RETRACTED: EvidenceStatus.RETRACTED,
}
KNOWLEDGE_STATUS_MAP = {
    "UNVERIFIED": EvidenceStatus.UNVERIFIED,
    "VERIFIED": EvidenceStatus.VERIFIED,
    "DISPUTED": EvidenceStatus.DISPUTED,
    "RETRACTED": EvidenceStatus.RETRACTED,
}
TRUST_STATUS_MAP = {
    "UNASSESSED": SourceTrustStatus.UNASSESSED,
    "TRUSTED": SourceTrustStatus.TRUSTED,
    "CAUTION": SourceTrustStatus.CAUTION,
    "UNTRUSTED": SourceTrustStatus.UNTRUSTED,
}
STOPWORDS = {
    "about",
    "after",
    "analysis",
    "analyze",
    "argentai",
    "could",
    "current",
    "market",
    "markets",
    "please",
    "should",
    "there",
    "these",
    "those",
    "today",
    "trade",
    "trading",
    "what",
    "when",
    "where",
    "which",
    "would",
}


def _aware(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value


def _requested_instruments(user_text: str) -> list[str]:
    matches = re.findall(r"(?<![A-Z])([A-Z]{3}/?[A-Z]{3})(?![A-Z])", user_text.upper())
    return sorted(
        {
            f"{match[:3]}/{match[-3:]}"
            for match in matches
            if match[:3] in KNOWN_INSTRUMENT_CODES
            and match[-3:] in KNOWN_INSTRUMENT_CODES
        }
    )


def _knowledge_documents(
    session: Session,
    user_text: str,
):
    service = KnowledgeService(session)
    terms = [
        term.lower()
        for term in re.findall(r"[A-Za-z]{4,}", user_text)
        if term.lower() not in STOPWORDS
    ]
    documents = {}
    for term in dict.fromkeys(terms[:5]):
        for document in service.search_documents(
            query=term,
            verification_status="VERIFIED",
            limit=3,
        ):
            documents[document.id] = document
    return list(documents.values())[:5]


def build_assistant_evidence_context(
    session: Session,
    user_text: str,
) -> str:
    """Build a compact, ranked context from existing sourced Argentai records."""
    now = datetime.now(UTC)
    instruments = _requested_instruments(user_text)
    evidence: list[IntelligenceEvidence] = []

    articles = session.scalars(
        select(NewsArticle)
        .order_by(NewsArticle.received_at.desc())
        .limit(8)
    ).all()
    for article in articles:
        received_at = _aware(article.received_at) or now
        evidence.append(
            IntelligenceEvidence(
                evidence_type=EvidenceType.NEWS,
                source=article.provider or "unknown_news_source",
                source_reference=article.article_url,
                observed_at=received_at,
                published_at=_aware(article.source_published_at),
                received_at=received_at,
                status=STATUS_MAP[article.status],
                content=(
                    f"Headline: {article.headline}\n"
                    f"Summary: {article.summary or 'Not provided'}\n"
                    f"Category: {article.category.value}\n"
                    f"URL: {article.article_url or 'Not provided'}\n"
                    f"Image URL: {article.image_url or 'Not provided'}"
                ),
            )
        )

    events = session.scalars(
        select(EconomicEvent)
        .where(
            EconomicEvent.scheduled_at >= now - timedelta(days=1),
            EconomicEvent.scheduled_at <= now + timedelta(days=7),
        )
        .order_by(EconomicEvent.scheduled_at.asc())
        .limit(8)
    ).all()
    for event in events:
        received_at = _aware(event.received_at) or now
        event_instruments = tuple(
            instrument
            for instrument in instruments
            if event.currency
            and event.currency.upper() in instrument.replace("/", "")
        )
        evidence.append(
            IntelligenceEvidence(
                evidence_type=EvidenceType.ECONOMIC_EVENT,
                source=event.provider or "unknown_calendar_source",
                source_reference=event.source_url,
                observed_at=received_at,
                published_at=_aware(event.source_published_at),
                received_at=received_at,
                status=EvidenceStatus.UNVERIFIED,
                instruments=event_instruments,
                content=(
                    f"Event: {event.event_name}\n"
                    f"Currency: {event.currency or 'Unknown'}\n"
                    f"Scheduled: {_aware(event.scheduled_at).isoformat()}\n"
                    f"Actual: {event.actual_value or 'Pending'}\n"
                    f"Forecast: {event.forecast_value or 'Unavailable'}\n"
                    f"Previous: {event.previous_value or 'Unavailable'}\n"
                    f"Revised previous: {event.revised_previous_value or 'Not reported'}\n"
                    f"Impact: {event.impact_level or 'Unknown'}\n"
                    f"Source confidence: {event.source_confidence or 'Not assessed'}\n"
                    f"Source: {event.source_url or 'Not provided'}"
                ),
            )
        )

    market_rows = session.scalars(
        select(MarketDataRecord)
        .where(MarketDataRecord.data_type.in_([
            MarketDataType.CANDLE,
            MarketDataType.QUOTE,
        ]))
        .order_by(MarketDataRecord.recorded_at.desc())
        .limit(60)
    ).all()
    normalized_targets = {item.replace("/", "") for item in instruments}
    selected_market_rows = []
    market_row_counts = {}
    max_rows_per_group = 3 if instruments else 1
    max_market_rows = 20 if instruments else 12
    for item in market_rows:
        normalized_instrument = item.instrument.replace("/", "").upper()
        if instruments and normalized_instrument not in normalized_targets:
            continue
        group_key = (
            normalized_instrument,
            item.data_type,
            item.timeframe,
        )
        count = market_row_counts.get(group_key, 0)
        if count >= max_rows_per_group:
            continue
        selected_market_rows.append(item)
        market_row_counts[group_key] = count + 1
        if len(selected_market_rows) >= max_market_rows:
            break
    market_rows = selected_market_rows

    for item in market_rows:
        observed_at = _aware(item.recorded_at) or now
        received_at = _aware(item.received_at) or now
        if item.data_type == MarketDataType.CANDLE:
            content = (
                f"Instrument: {item.instrument}\n"
                f"Timeframe: {item.timeframe or 'Unknown'}\n"
                f"Open: {item.open_price}\n"
                f"High: {item.high_price}\n"
                f"Low: {item.low_price}\n"
                f"Close: {item.close_price}\n"
                "Classification: stored candle; not guaranteed live."
            )
            evidence_type = EvidenceType.MARKET_CANDLE
        else:
            content = (
                f"Instrument: {item.instrument}\n"
                f"Bid: {item.bid_price}\n"
                f"Ask: {item.ask_price}\n"
                "Classification: stored quote; not guaranteed live."
            )
            evidence_type = EvidenceType.MARKET_QUOTE
        evidence.append(
            IntelligenceEvidence(
                evidence_type=evidence_type,
                source=item.provider or "unknown_market_data_provider",
                source_reference=item.source_reference,
                observed_at=observed_at,
                published_at=None,
                received_at=received_at,
                status=EvidenceStatus.UNVERIFIED,
                instruments=(item.instrument.upper(),),
                content=content,
            )
        )

    documents = _knowledge_documents(session, user_text)
    sources = KnowledgeService(session).search_sources(limit=100)
    for document in documents:
        matching_sources = [
            source
            for source in sources
            if (
                document.source_reference
                and source.reference == document.source_reference
            )
            or source.name.strip().casefold()
            == document.source_name.strip().casefold()
        ]
        trust_status = None
        if len(matching_sources) == 1:
            trust_status = TRUST_STATUS_MAP.get(
                matching_sources[0].trust_status.strip().upper()
            )
        observed_at = _aware(document.updated_at) or now
        evidence.append(
            IntelligenceEvidence(
                evidence_type=EvidenceType.KNOWLEDGE_REFERENCE,
                source=document.source_name or "unknown_knowledge_source",
                source_reference=document.source_reference,
                observed_at=observed_at,
                published_at=_aware(document.published_at),
                status=KNOWLEDGE_STATUS_MAP.get(
                    document.verification_status.upper(),
                    EvidenceStatus.UNVERIFIED,
                ),
                source_trust_status=trust_status,
                content=(
                    f"Title: {document.title}\n"
                    f"Category: {document.category}\n"
                    f"Source: {document.source_name}\n"
                    f"Reference: {document.source_reference or 'Not provided'}\n"
                    f"Summary: {document.summary or 'Not provided'}\n"
                    f"Content: {document.content[:MAX_EVIDENCE_ITEM_CHARACTERS]}"
                ),
            )
        )

    if not evidence:
        return (
            "No stored market, news, calendar, or verified knowledge evidence "
            "was available for this request. Do not infer current market conditions."
        )

    context = IntelligenceContext(
        created_at=now,
        instruments=tuple(instruments or ["GLOBAL"]),
        evidence=tuple(evidence),
    )
    if instruments:
        relevant = EvidenceRelevanceFilter().filter_for_context(context)
        selected = [
            item
            for instrument in instruments
            for item in relevant.get(instrument, ())
        ]
    else:
        selected = list(context.evidence)

    if not selected:
        return (
            "No stored market observations matched the requested instrument(s). "
            "Other available sourced news and calendar evidence is not a substitute "
            "for current price data."
        )

    ranked_context = IntelligenceContext(
        created_at=now,
        instruments=tuple(instruments or ["GLOBAL"]),
        evidence=tuple(selected),
    )
    ranked = IntelligencePrioritizationService().rank(ranked_context)
    quality_service = EvidenceQualityService()
    lines = [
        "ARGENTAI DATABASE EVIDENCE — may be delayed; never treat stored observations "
        "as live prices.",
    ]
    for index, item in enumerate(ranked[:MAX_EVIDENCE_ITEMS], start=1):
        record = item.evidence
        quality = quality_service.assess(record)
        timestamps = [
            f"observed={record.observed_at.isoformat()}",
        ]
        if record.published_at is not None:
            timestamps.append(f"published={record.published_at.isoformat()}")
        if record.received_at is not None:
            timestamps.append(f"received={record.received_at.isoformat()}")
        reference = record.source_reference or "not provided"
        content = record.content[:MAX_EVIDENCE_ITEM_CHARACTERS]
        trust_status = (
            record.source_trust_status.value
            if record.source_trust_status is not None
            else "not_assessed"
        )
        lines.append(
            f"{index}. type={record.evidence_type.value}; "
            f"source={record.source}; status={record.status.value}; "
            f"trust={trust_status}; quality={quality.quality_score}; "
            f"freshness={'fresh' if item.freshness_score > 0 else 'stale'}; "
            f"{'; '.join(timestamps)}; reference={reference}\n"
            f"{content}"
        )

    return "\n\n".join(lines)[:MAX_EVIDENCE_CONTEXT_CHARACTERS]
