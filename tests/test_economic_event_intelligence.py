
from datetime import UTC, datetime

from app.intelligence.assembler import IntelligenceEvidenceAssembler
from app.intelligence.context import EvidenceType
from app.news.providers import EconomicEventData


def make_event(
    actual_value: str | None,
    forecast_value: str | None,
) -> EconomicEventData:
    now = datetime.now(UTC)

    return EconomicEventData(
        provider="test_calendar",
        external_id="event-001",
        event_name="Consumer Price Index",
        country_code="US",
        currency="USD",
        scheduled_at=now,
        actual_value=actual_value,
        forecast_value=forecast_value,
        previous_value="2.5%",
        impact_level="high",
        published_at=now,
        source_url="https://example.com/event",
        received_at=now,
    )


def assemble_event(event: EconomicEventData):
    return IntelligenceEvidenceAssembler().assemble(
        instruments=["EURUSD"],
        articles=[],
        events=[event],
        candles=[],
        quotes=[],
    )


def test_economic_event_includes_calculated_surprise():
    context = assemble_event(make_event("3.5%", "3.0%"))

    evidence = context.evidence[0]

    assert evidence.evidence_type == EvidenceType.ECONOMIC_EVENT
    assert "Numeric surprise difference: 0.5" in evidence.content
    assert "Numeric comparison: above_forecast" in evidence.content
    assert "Consumer Price Index" in evidence.content
    assert "test_calendar" == evidence.source


def test_economic_event_handles_missing_actual_value():
    context = assemble_event(make_event(None, "3.0%"))

    evidence = context.evidence[0]

    assert evidence.evidence_type == EvidenceType.ECONOMIC_EVENT
    assert "Economic surprise: Insufficient actual/forecast data" in (
        evidence.content
    )
    assert "Numeric comparison" not in evidence.content


def test_economic_event_handles_missing_forecast_value():
    context = assemble_event(make_event("3.5%", None))

    evidence = context.evidence[0]

    assert "Economic surprise: Insufficient actual/forecast data" in (
        evidence.content
    )
