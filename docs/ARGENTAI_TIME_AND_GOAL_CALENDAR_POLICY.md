# Argentai Canonical Time and Goal Calendar Policy

**Status:** Adopted for Phase Six acceptance  
**Canonical time standard:** UTC

## System-wide rule

Argentai's canonical timestamp reference across information, market data, journal, risk, goals, and evaluation workflows is UTC. Each subsystem must require explicit timezone information at its input boundary and normalize timestamps to UTC before persistence or comparison. Phase Six applies this rule to goal and capital-ledger timestamps; remaining subsystems adopt it as they are reviewed.

Provider-supplied source timestamps and timezone/provenance metadata should be retained where available. Date-only economic events must remain date-only with their source timezone or session context; they must not be assigned an invented time.

## Goal evaluation calendar

Goal evaluation windows are half-open intervals: `[period_start, period_end)`. Each evaluation covers exactly one UTC calendar period:

- DAILY: 00:00 UTC to 00:00 UTC the following day.
- WEEKLY: Monday 00:00 UTC to the following Monday 00:00 UTC.
- MONTHLY: first day of the month at 00:00 UTC to the first day of the next month at 00:00 UTC.
- YEARLY: January 1 at 00:00 UTC to January 1 of the following year at 00:00 UTC.

An evaluation is valid only when its complete calendar window falls within the goal version's effective window. A goal introduced or superseded part-way through a calendar period cannot claim a partial period evaluation. The first complete period inside that version's effective window is eligible.

The exclusive end prevents an observation at a boundary from being counted in two adjacent periods. Equivalent timestamps supplied with different explicit offsets are normalized to UTC before validation, persistence, and comparison.

## Market-specific calendars

UTC is the common timeline, not a replacement for market calendars. Exchange timezone, trading sessions, holidays, daylight-saving rules, and provider publication conventions remain market/source metadata and must be respected when interpreting market activity.

Local time is a presentation concern only. It must not alter stored timestamps, evaluation boundaries, or risk calculations.

## Scope and safety

This policy does not add a paid calendar dependency or new calendar subsystem. It does not change trading authority, approval requirements, risk limits, evidence trust, or execution behavior.
