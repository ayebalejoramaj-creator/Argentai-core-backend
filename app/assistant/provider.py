import httpx

from app.core.config import settings
from app.assistant.prompts import SYSTEM_INSTRUCTIONS
from app.assistant.schemas import AssistantMessage


class AssistantProviderUnavailable(RuntimeError):
    """Raised when no external model provider is configured."""


class AssistantProviderError(RuntimeError):
    """Raised when the configured model provider cannot complete a request."""


class OpenAICompatibleProvider:
    """Small adapter for an OpenAI-compatible chat-completions endpoint."""

    async def complete(self, messages: list[AssistantMessage]) -> tuple[str, str]:
        api_key = settings.assistant_api_key.strip()
        endpoint = settings.assistant_api_base_url.strip().rstrip("/")
        model = settings.assistant_model.strip()

        if not api_key or not endpoint or not model:
            raise AssistantProviderUnavailable(
                "The assistant model provider is not configured."
            )

        payload = {
            "model": model,
            "messages": [
                {"role": "system", "content": SYSTEM_INSTRUCTIONS},
                *[
                    {"role": message.role, "content": message.content}
                    for message in messages
                ],
            ],
            "temperature": 0.4,
        }

        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                response = await client.post(
                    f"{endpoint}/chat/completions",
                    headers={
                        "Authorization": f"Bearer {api_key}",
                        "Content-Type": "application/json",
                    },
                    json=payload,
                )
                response.raise_for_status()
                data = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise AssistantProviderError(
                "The assistant provider request failed."
            ) from exc

        try:
            content = data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise AssistantProviderError(
                "The assistant provider returned an unexpected response."
            ) from exc

        if not isinstance(content, str) or not content.strip():
            raise AssistantProviderError(
                "The assistant provider returned an empty response."
            )

        return content.strip(), model
