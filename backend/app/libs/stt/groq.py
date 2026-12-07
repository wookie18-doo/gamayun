import asyncio

from openai import APIError, AsyncOpenAI

from app.libs.stt.errors import SpeechToTextError

_EXTENSIONS = {
    "audio/ogg": "ogg",
    "audio/mpeg": "mp3",
    "audio/mp4": "m4a",
    "audio/webm": "webm",
    "audio/wav": "wav",
}


class GroqWhisper:
    """Whisper large-v3 on Groq, through the OpenAI-compatible API."""

    def __init__(
        self, client: AsyncOpenAI, *, model: str, timeout_s: float = 60.0
    ) -> None:
        self._client = client
        self._model = model
        self._timeout_s = timeout_s

    async def transcribe(self, audio: bytes, *, language: str, mime: str) -> str:
        """
        Transcribe a recording.

        :param audio: file content.
        :param language: ISO 639-1 language code of the speech.
        :param mime: media type of the file.
        :raises SpeechToTextError: on API failure, timeout or an empty result.
        :return: the transcript.
        """
        extension = _EXTENSIONS.get(mime, "ogg")
        try:
            async with asyncio.timeout(self._timeout_s):
                response = await self._client.audio.transcriptions.create(
                    file=(f"voice.{extension}", audio, mime),
                    model=self._model,
                    language=language,
                    response_format="json",
                )
        except (APIError, TimeoutError) as exc:
            raise SpeechToTextError(f"transcription failed: {type(exc).__name__}") from exc
        text = (response.text or "").strip()
        if not text:
            raise SpeechToTextError("the transcript is empty")
        return text

    async def aclose(self) -> None:
        """Close the HTTP client."""
        await self._client.close()
