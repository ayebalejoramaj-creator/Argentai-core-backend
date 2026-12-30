from app.assistant.local_agent import ArgentaiLocalAgent
from app.assistant.schemas import AssistantMessage


def user_message(text: str) -> list[AssistantMessage]:
    return [AssistantMessage(role="user", content=text)]


def test_local_agent_uses_agreed_personality_for_identity():
    reply = ArgentaiLocalAgent().respond(user_message("Who are you?"))
    assert reply.provider == "local"
    assert "witty friend" in reply.message
    assert reply.intent == "identity"


def test_local_agent_refuses_to_invent_missing_market_evidence():
    reply = ArgentaiLocalAgent().respond(
        user_message("Analyze EUR/USD"),
        evidence_context="No stored market, news, calendar, or verified knowledge evidence.",
    )
    assert "NO TRADE" in reply.message
    assert "invent" in reply.message
    assert reply.intent == "market_evidence"


def test_local_agent_reports_stored_evidence_as_not_live_or_a_signal():
    evidence = (
        "ARGENTAI DATABASE EVIDENCE — may be delayed\n"
        "1. type=market_candle; source=test-feed; status=unverified\n"
        "Instrument: EUR/USD\n"
        "Classification: stored candle; not guaranteed live."
    )
    reply = ArgentaiLocalAgent().respond(
        user_message("What is happening with EUR/USD?"),
        evidence_context=evidence,
    )
    assert "not guaranteed live" in reply.message
    assert "not a trade signal" in reply.message
    assert "test-feed" in reply.message


def test_local_agent_preserves_human_trade_authority():
    reply = ArgentaiLocalAgent().respond(user_message("Open a trade now"))
    assert "cannot place" in reply.message
    assert "Human approval" in reply.message


def test_local_agent_is_honest_about_bounded_language_understanding():
    reply = ArgentaiLocalAgent().respond(user_message("Tell me a complicated story"))
    assert reply.intent == "bounded_fallback"
    assert "does not yet have" in reply.message
