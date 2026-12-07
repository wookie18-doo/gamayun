import httpx
import pytest
from openai import AsyncOpenAI

from app.libs.stt.errors import SpeechToTextError
from app.libs.stt.groq import GroqWhisper


def _whisper(handler: httpx.MockTransport) -> GroqWhisper:
    client = AsyncOpenAI(
        api_key="key",
        base_url="https://stt.test/v1",
        http_client=httpx.AsyncClient(transport=handler),
        max_retries=0,
    )
    return GroqWhisper(client, model="whisper-large-v3", timeout_s=5)


async def test_transcribe_sends_language_model_and_file() -> None:
    """The request names the model and language and carries the audio."""
    seen: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["path"] = request.url.path
        seen["body"] = request.content
        return httpx.Response(200, json={"text": "  Привет, мир  "})

    text = await _whisper(httpx.MockTransport(handler)).transcribe(
        b"OGGDATA", language="ru", mime="audio/ogg"
    )
    assert text == "Привет, мир"
    assert seen["path"] == "/v1/audio/transcriptions"
    body = seen["body"]
    assert isinstance(body, bytes)
    assert b"whisper-large-v3" in body
    assert b"OGGDATA" in body
    assert b'name="language"' in body
    assert b"voice.ogg" in body


async def test_errors_and_empty_results_are_mapped() -> None:
    """API failures and empty transcripts raise SpeechToTextError."""

    def failing(request: httpx.Request) -> httpx.Response:
        return httpx.Response(500, json={"error": {"message": "boom"}})

    with pytest.raises(SpeechToTextError, match="failed"):
        await _whisper(httpx.MockTransport(failing)).transcribe(
            b"x", language="ru", mime="audio/ogg"
        )

    def empty(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"text": "   "})

    with pytest.raises(SpeechToTextError, match="empty"):
        await _whisper(httpx.MockTransport(empty)).transcribe(
            b"x", language="ru", mime="audio/ogg"
        )
