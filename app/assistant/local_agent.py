"""Provider-independent, deterministic conversational core for Argentai.

This agent handles bounded intents and grounded evidence summaries locally.
It deliberately does not pretend to be a general-purpose language model.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from app.assistant.schemas import AssistantMessage

INSTRUMENT_PATTERN = re.compile(
    r"(?<![A-Z])([A-Z]{3}/?[A-Z]{3})(?![A-Z])",
    re.IGNORECASE,
)
KNOWN_CODES = {
    "AUD", "BTC", "CAD", "CHF", "CNY", "ETH", "EUR", "GBP",
    "JPY", "NZD", "USD", "XAG", "XAU",
}


@dataclass(frozen=True)
class AgentReply:
    message: str
    intent: str
    model: str = "argentai-local-core-v1"
    provider: str = "local"


class ArgentaiLocalAgent:
    """A small local intent-and-evidence agent with the agreed personality."""

    def respond(
        self,
        messages: list[AssistantMessage],
        evidence_context: str | None = None,
    ) -> AgentReply:
        if not messages or messages[-1].role != "user":
            raise ValueError("The local agent requires a final user message.")

        question = messages[-1].content.strip()
        normalized = question.casefold()
        if self._is_greeting(normalized):
            return AgentReply(
                "Hey. I'm here. What are we working on?",
                "greeting",
            )
        if self._asks_capabilities(normalized):
            return AgentReply(
                "I can help with Argentai's stored market evidence, sourced "
                "news and calendar records, strategy and risk explanations, "
                "and your saved chat context. I will tell you when evidence "
                "is missing or stale. This local core is deliberately bounded: "
                "it is not a general-purpose language model, and I won't make "
                "up an answer to cover that gap.",
                "capabilities",
            )
        if self._asks_identity(normalized):
            return AgentReply(
                "I'm Argentai: think like a genius, plan like a strategist, "
                "speak like a witty friend, and operate with discipline. "
                "Casual when we're chatting; precise and evidence-led when "
                "we're analysing.",
                "identity",
            )
        instruments = self._instruments(question)
        if instruments or self._is_market_question(normalized):
            return AgentReply(
                self._market_response(instruments, evidence_context),
                "market_evidence",
            )
        if self._is_trading_action(normalized):
            return AgentReply(
                "I can analyse and prepare information for your review, but "
                "I cannot place, modify, or close trades. Human approval stays "
                "mandatory; no-trade is always an option.",
                "trading_authority",
            )
        if self._is_personality_or_settings(normalized):
            return AgentReply(
                "Personality is set: witty and approachable in conversation, "
                "serious and exacting in analysis. I can explain the current "
                "chat capabilities, but changing account settings or "
                "infrastructure requires the authorised settings workflow.",
                "assistant_settings",
            )
        return AgentReply(
            "I can work with defined Argentai tasks and evidence, but this "
            "local version does not yet have the open-ended language "
            "understanding of a full language model. Give me a specific "
            "instrument, a question about stored evidence, or a risk/strategy "
            "topic and I'll handle it without inventing facts.",
            "bounded_fallback",
        )

    @staticmethod
    def _is_greeting(text: str) -> bool:
        return bool(re.fullmatch(
            r"(?:hi|hello|hey|yo|good morning|good afternoon|good evening)"
            r"[.! ]*",
            text,
        ))

    @staticmethod
    def _asks_capabilities(text: str) -> bool:
        return any(term in text for term in (
            "what can you do", "what do you do", "your capabilities",
            "help me use you", "how can you help",
        ))

    @staticmethod
    def _asks_identity(text: str) -> bool:
        return any(term in text for term in (
            "who are you", "your personality", "how do you behave",
        ))

    @staticmethod
    def _is_trading_action(text: str) -> bool:
        return any(term in text for term in (
            "place a trade", "open a trade", "close my trade",
            "execute this trade", "modify my stop", "move my stop",
        ))

    @staticmethod
    def _is_personality_or_settings(text: str) -> bool:
        return any(term in text for term in (
            "change your settings", "change your personality",
            "your chat settings", "your configuration",
        ))

    @staticmethod
    def _is_market_question(text: str) -> bool:
        return any(term in text for term in (
            "market", "forex", "price", "quote", "chart", "trading",
            "breakout", "retest", "trend", "range", "gold",
        ))

    @staticmethod
    def _instruments(text: str) -> list[str]:
        found = set()
        for match in INSTRUMENT_PATTERN.findall(text.upper()):
            normalized = f"{match[:3]}/{match[-3:]}"
            if match[:3] in KNOWN_CODES and match[-3:] in KNOWN_CODES:
                found.add(normalized)
        return sorted(found)

    @staticmethod
    def _market_response(
        instruments: list[str],
        evidence_context: str | None,
    ) -> str:
        if not evidence_context or "No stored market" in evidence_context:
            target = ", ".join(instruments) if instruments else "the requested market"
            return (
                f"I can't make a grounded assessment of {target} yet. "
                "Argentai has no matching stored market evidence for this "
                "request. I won't invent a price, direction, setup, or signal. "
                "For now: NO TRADE / no assessment until suitable, timestamped "
                "market data is available."
            )
        if "No stored market observations matched" in evidence_context:
            return (
                "I found no stored price observations matching the requested "
                "instrument. Other news or calendar records cannot substitute "
                "for price data. No directional conclusion is justified; "
                "NO TRADE until matching evidence is available."
            )

        evidence_lines = [
            line.strip()
            for line in evidence_context.splitlines()
            if line.strip() and (
                re.match(r"^\d+\. type=", line.strip())
                or line.startswith("Instrument:")
                or line.startswith("Headline:")
                or line.startswith("Event:")
                or line.startswith("Classification:")
            )
        ]
        if not evidence_lines:
            return (
                "I found stored evidence, but it is not in a form this local "
                "agent can safely interpret. No market conclusion or trade "
                "proposal is justified."
            )
        sample = "\n".join(f"- {line[:500]}" for line in evidence_lines[:8])
        label = ", ".join(instruments) if instruments else "the requested market"
        return (
            f"Here's what Argentai has stored for {label}. These are database "
            "observations, not guaranteed live prices, and stored evidence "
            "alone is not a trade signal:\n"
            f"{sample}\n"
            "I have not generated or approved a trade. A strategy evaluation "
            "and the independent risk gate are required before any proposal "
            "can be considered."
        )
