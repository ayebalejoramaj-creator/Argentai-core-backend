# Phase 7 — Argentai AI communication foundation

## Implemented on this feature branch

- `GET /api/v1/assistant/status`: owner-only readiness summary without exposing secrets.
- `POST /api/v1/assistant/chat`: owner-authenticated chat through one configurable OpenAI-compatible provider. Market/news/economic questions are enriched with ranked stored evidence from Argentai's database.
- `GET /api/v1/assistant/conversations`: list the owner's unexpired conversations.
- `GET /api/v1/assistant/conversations/{id}`: retrieve one owner's messages.
- `DELETE /api/v1/assistant/conversations/{id}`: permanently delete the conversation and its messages.
- Conversations are owner-scoped, use a rolling 180-day access expiry, and supply recent saved messages as context on later turns.
- `POST /api/v1/assistant/voice/transcribe`: owner-authenticated transcription, capped at 15 MB with an audio MIME allowlist. Audio and transcript are not saved by this endpoint.
- `GET /api/v1/assistant/news`: owner-authenticated stored headlines with category, verification-status, and headline-search filters. Source and publication/received timestamps are preserved, and source-provided HTTP(S) image URLs are returned when the source feed provides them.
- `GET /api/v1/assistant/chart`: returns stored OHLC observations and per-point provider/timestamp provenance.
- `GET /api/v1/assistant/chart.svg`: creates a lightweight SVG candlestick image from stored OHLC observations. It does not fabricate or fetch prices.
- Official RSS/Atom ingestion extracts image URLs from media thumbnails, image enclosures, and image content metadata. URLs are validated as HTTP(S) and stored with the source article.
- Argentai communication and trading-safety instructions live in `app/assistant/prompts.py`.
- Evidence enrichment reuses Argentai's freshness, quality, relevance, and prioritization services. It does not fetch live data; missing or stale records are identified as such.
- Provider requests are bounded to 12,000 conversation characters, 6,000 evidence characters, and 1,200 completion tokens.
- All assistant endpoints require the configured Argentai owner identity. Provider credentials remain backend-only.
- These routes do not place trades, alter risk limits, or change infrastructure.

## Configuration

Optional backend environment variables:

- `ARGENTAI_ASSISTANT_API_KEY`
- `ARGENTAI_ASSISTANT_API_BASE_URL` (defaults to Groq's OpenAI-compatible endpoint)
- `ARGENTAI_ASSISTANT_MODEL` (defaults to `openai/gpt-oss-120b`)
- `ARGENTAI_ASSISTANT_TRANSCRIPTION_MODEL` (defaults to `whisper-large-v3-turbo`)

Without a key and model, chat and transcription return HTTP 503. No ChatGPT subscription access or free API quota is assumed. No provider credentials have been added, and no paid calls have been made.


## Default provider selection

The initial default is **GroqCloud** (a separate provider from xAI's Grok), using its OpenAI-compatible API. The default chat model is `openai/gpt-oss-120b`; voice transcription uses `whisper-large-v3-turbo`. Both are supported by the same provider, so no Claude/Grok agent dependency or extra SDK is needed.

Groq publishes a free plan, but the exact limits for an organization are shown in its console and can change. The current default does not activate an account or make calls: an API key is still required. The configured adapter also caps chat context and output tokens.

**Privacy gate:** Groq states that inference inputs/outputs are not used to train its models, but reliability/abuse logs may retain them for up to 30 days by default. Its Data Controls documentation says all customers can enable Zero Data Retention (ZDR) for inference. Enable ZDR in the provider console before sending private Argentai trading context. Do not put the provider key in the repository or frontend.

## Integration status

The companion `feature/command-centre-foundation` branch now contains the authenticated Command Centre integration for:

- Provider readiness gating before chat and voice controls are enabled.
- Chat requests, persistent conversation IDs, saved-history retrieval, new conversations, and permanent deletion.
- Voice-note upload using multipart form data; the UI asks the user to review the transcript before sending it.
- Stored news headlines with source links and source-provided images only.
- Authenticated SVG candlestick rendering and structured chart provenance (provider, count, latest observation).

The AI PR is stacked on that Command Centre branch so CI evaluates the combined application. The Command Centre remains a draft while approved artwork and visual finishing are outstanding.

## Remaining integration work

1. Add a real notification/delivery mechanism only after choosing a delivery channel and explicit user preferences. The current news endpoint reads existing stored headlines; it does not push alerts.
2. Extend image extraction to additional news providers when those feeds expose reliable source image metadata. Articles without source images return `image_url: null`; Argentai does not invent images.
3. Configure and test a provider only after the user chooses a provider and accepts its pricing/privacy terms.
4. Run the full CI suite and migration checks against the stacked feature branch. The new migration is not applied to Neon.
5. Keep all trading decisions advisory and subject to the existing human approval gate.

## Deployment policy

This is a reviewable feature branch. No production environment variables, Neon schema, production deployment, or live-trading settings are changed. The new migration adds owner-scoped conversation tables and the optional news image URL column. It must be reviewed and explicitly applied through the normal deployment process before persistent memory and article images can run against a deployed database.

## Command Centre API contract

All endpoints below require the authenticated Argentai owner session.

- Read readiness: `GET /api/v1/assistant/status`
- Send a chat message: `POST /api/v1/assistant/chat`

Example request:

```json
{
  "messages": [
    {"role": "user", "content": "Analyze EUR/USD using the latest stored evidence."}
  ]
}
```

The response includes `message`, `model`, `conversation_id`, and `conversation_persisted`. Send the returned conversation ID with the next chat request to continue the same saved conversation.

- Conversation history: `GET /api/v1/assistant/conversations`
- One conversation: `GET /api/v1/assistant/conversations/{conversation_id}`
- Delete one conversation: `DELETE /api/v1/assistant/conversations/{conversation_id}`
- Sourced headlines: `GET /api/v1/assistant/news`
- Structured market chart: `GET /api/v1/assistant/chart?instrument=EUR/USD&timeframe=1h`
- Chart image: `GET /api/v1/assistant/chart.svg?instrument=EUR/USD&timeframe=1h`
- Voice transcription: `POST /api/v1/assistant/voice/transcribe` using multipart form field `audio`

The frontend should show the readiness status before enabling chat or voice controls, preserve the conversation ID while a conversation is open, and display market-data timestamps and provider provenance alongside charts.
