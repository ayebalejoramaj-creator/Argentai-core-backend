from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from pydantic import BaseModel

from app.assistant.provider import AssistantProviderError, AssistantProviderUnavailable
from app.assistant.voice import transcribe_audio
from app.auth.neon import AuthenticatedUser, require_argentai_owner

router = APIRouter(prefix="/api/v1/assistant", tags=["Assistant"])
MAX_AUDIO_BYTES = 15 * 1024 * 1024
ALLOWED_AUDIO_TYPES = {
    "audio/mpeg",
    "audio/mp3",
    "audio/mp4",
    "audio/m4a",
    "audio/wav",
    "audio/x-wav",
    "audio/webm",
    "audio/ogg",
}


class VoiceTranscriptionResponse(BaseModel):
    status: str = "success"
    transcript: str
    persisted: bool = False


@router.post("/voice/transcribe", response_model=VoiceTranscriptionResponse)
async def transcribe_voice_note(
    audio: UploadFile = File(...),
    user: AuthenticatedUser = Depends(require_argentai_owner),
) -> VoiceTranscriptionResponse:
    """Transcribe a private voice note; audio and transcript are not stored."""
    del user
    try:
        content_type = (audio.content_type or "").split(";", 1)[0].strip().lower()
        if content_type not in ALLOWED_AUDIO_TYPES:
            raise HTTPException(
                status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
                detail="Unsupported audio format.",
            )

        content = await audio.read(MAX_AUDIO_BYTES + 1)
        if not content:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="The uploaded audio file is empty.",
            )
        if len(content) > MAX_AUDIO_BYTES:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail="Audio files must be 15 MB or smaller.",
            )

        try:
            transcript = await transcribe_audio(
                filename=audio.filename or "voice-note",
                content_type=content_type,
                content=content,
            )
        except AssistantProviderUnavailable as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=str(exc),
            ) from exc
        except AssistantProviderError as exc:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=str(exc),
            ) from exc

        return VoiceTranscriptionResponse(transcript=transcript)
    finally:
        await audio.close()
