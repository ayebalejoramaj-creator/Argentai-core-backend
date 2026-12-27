# Phase 7 — Argentai AI communication foundation

## Current implementation slice

- `POST /api/v1/assistant/chat`: owner-authenticated chat completion using an OpenAI-compatible provider.
- `POST /api/v1/assistant/voice/transcribe`: owner-authenticated audio transcription, limited to 15 MB and supported audio MIME types.
- `GET /api/v1/assistant/news`: owner-authenticated retrieval of sourced headlines already stored by the news ingestion subsystem.
- Communication and trading-safety instructions live in `app/assistant/prompts.py`.
- All three endpoints require the configured Argentai owner identity. Provider credentials are backend environment variables only; they are never returned to the browser.
- Chat messages are persisted in owner-scoped conversation records; voice recordings and transcripts are not persisted.
- Conversations expire 180 days after their latest activity. The owner can list, retrieve, and permanently delete individual conversations.
- Every conversation lookup is filtered by the authenticated owner ID; message rows cascade-delete with their parent conversation.
- These routes do not place trades, alter risk limits, or modify infrastructure.

## Configuration

Optional backend environment variables:

- `ARGENTAI_ASSISTANT_API_KEY`
- `ARGENTAI_ASSISTANT_API_BASE_URL` (defaults to the OpenAI API base URL)
- `ARGENTAI_ASSISTANT_MODEL`
- `ARGENTAI_ASSISTANT_TRANSCRIPTION_MODEL` (defaults to `whisper-1`)

Without a key and model, chat and transcription return HTTP 503. This is intentional: no hidden provider, free quota, or ChatGPT subscription access is assumed. A compatible provider can be selected later without changing the route contract.

## Remaining work

1. Add automated route/provider tests and complete CI validation.
2. Add owner-scoped persistent memory with explicit retention and deletion controls.
3. Add news relevance filters and delivery preferences; keep source, publication time, and received time visible.
4. Add image/chart response contracts. Prefer internally rendered charts from verified market data; do not invent visual market evidence.
5. Connect the Command Centre chat, voice upload, news feed, and image display.
6. Evaluate provider cost, latency, privacy, and quality before enabling real calls.
7. Keep all trading decisions advisory and subject to the existing human approval gate.

## Deployment policy

This branch is a reviewable feature branch. No production environment variables, Neon schema, production deployment, or live-trading settings are changed by this work.
