import logging

import httpx

from app.assistant.provider import (
    AssistantProviderError,
    AssistantProviderUnavailable,
)
from app.core.config import settings

logger = logging.getLogger(__name__)


async def transcribe_audio(filename: str, content_type: str, content: bytes) -> str:
    api_key = settings.assistant_api_key.strip()
    endpoint = settings.assistant_api_base_url.strip().rstrip("/")
    model = settings.assistant_transcription_model.strip()

    if not api_key or not endpoint or not model:
        raise AssistantProviderUnavailable(
            "Voice transcription is not configured."
        )

    try:
        async with httpx.AsyncClient(timeout=60.0) as client:
            response = await client.post(
                f"{endpoint}/audio/transcriptions",
                headers={"Authorization": f"Bearer {api_key}"},
                data={"model": model},
                files={"file": (filename, content, content_type)},
            )
            response.raise_for_status()
            payload = response.json()
    except httpx.HTTPStatusError as exc:
        logger.warning(
            "Argentai transcription provider rejected request: status=%s model=%s content_type=%s",
            exc.response.status_code,
            model,
            content_type,
        )
        raise AssistantProviderError(
            "The voice transcription provider rejected the request "
            f"(HTTP {exc.response.status_code})."
        ) from exc
    except httpx.HTTPError as exc:
        logger.warning(
            "Argentai transcription provider transport failure: error_type=%s model=%s",
            type(exc).__name__,
            model,
        )
        raise AssistantProviderError(
            "The voice transcription provider could not be reached."
        ) from exc
    except ValueError as exc:
        logger.warning(
            "Argentai transcription provider returned invalid JSON: model=%s",
            model,
        )
        raise AssistantProviderError(
            "The voice transcription provider returned an invalid response."
        ) from exc

    text = payload.get("text") if isinstance(payload, dict) else None
    if not isinstance(text, str) or not text.strip():
        logger.warning(
            "Argentai transcription provider response contained no transcript: model=%s",
            model,
        )
        raise AssistantProviderError(
            "The voice transcription provider returned no transcript."
        )
    return text.strip()
