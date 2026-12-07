from openai import AsyncOpenAI

from app.config.settings import Settings
from app.libs.embeddings.openrouter import OpenRouterEmbedder


def build_embedder(settings: Settings) -> OpenRouterEmbedder:
    """
    Build the embedder from settings, reusing the OpenRouter API key.

    :param settings: application settings.
    :return: embedder.
    """
    client = AsyncOpenAI(
        api_key=settings.openrouter_api_key,
        base_url=settings.emb_base_url,
        max_retries=2,
    )
    return OpenRouterEmbedder(
        client,
        model=settings.emb_model,
        dim=settings.emb_dim,
        timeout_s=settings.llm_timeout_s,
    )
