import deepl

from app.config.settings import Settings
from app.libs.translation.deepl_client import DeepLTranslator
from app.libs.translation.errors import TranslationError


def build_translator(settings: Settings) -> DeepLTranslator:
    """
    Build the DeepL translator from settings.

    :param settings: application settings.
    :raises TranslationError: if the API key is not configured.
    :return: translator.
    """
    if not settings.deepl_api_key:
        raise TranslationError("DEEPL_API_KEY is not set")
    client = deepl.DeepLClient(
        settings.deepl_api_key, server_url=settings.deepl_server_url
    )
    return DeepLTranslator(client, glossary_ids=settings.deepl_glossary_ids)
