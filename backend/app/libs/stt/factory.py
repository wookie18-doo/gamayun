from openai import AsyncOpenAI

from app.config.settings import Settings
from app.libs.stt.errors import SpeechToTextError
from app.libs.stt.groq import GroqWhisper


def build_stt(settings: Settings) -> GroqWhisper:
    """
    Build the Groq Whisper client from settings.

    :param settings: application settings.
    :raises SpeechToTextError: if the API key is not configured.
    :return: speech-to-text client.
    """
    if not settings.groq_api_key:
        raise SpeechToTextError("GROQ_API_KEY is not set")
    client = AsyncOpenAI(
        api_key=settings.groq_api_key, base_url=settings.groq_base_url, max_retries=2
    )
    return GroqWhisper(client, model=settings.stt_model, timeout_s=settings.stt_timeout_s)
