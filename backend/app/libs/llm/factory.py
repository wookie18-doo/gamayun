from openai import AsyncOpenAI

from app.config.settings import LLMSettings
from app.libs.llm.openrouter import OpenRouterLLM
from app.libs.llm.protocol import UsageCallback


def build_llm(
    settings: LLMSettings,
    on_usage: UsageCallback | None = None,
) -> OpenRouterLLM:
    """
    Build the OpenRouter LLM client from settings.

    :param settings: LLM settings.
    :param on_usage: awaited with accounting data after every call.
    :return: LLM client.
    """
    client = AsyncOpenAI(
        api_key=settings.openrouter_api_key,
        base_url=settings.openrouter_base_url,
        max_retries=0,
    )
    return OpenRouterLLM(
        client,
        max_concurrency=settings.llm_max_concurrency,
        timeout_s=settings.llm_timeout_s,
        on_usage=on_usage,
    )
