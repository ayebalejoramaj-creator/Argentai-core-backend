import httpx

from app.assistant.provider import (
    AssistantProviderError,
    AssistantProviderUnavailable,
)
from app.core.config import settings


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
    except (httpx.HTTPError, ValueError) as exc:
        raise AssistantProviderError(
            "The voice transcription provider request failed."
        ) from exc

    text = payload.get("text") if isinstance(payload, dict) else None
    if not isinstance(text, str) or not text.strip():
        raise AssistantProviderError(
            "The voice transcription provider returned no transcript."
        )
    return text.strip()
