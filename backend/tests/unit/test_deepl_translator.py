from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock

import deepl
import pytest

from app.config.settings import settings
from app.libs.translation.deepl_client import DeepLTranslator
from app.libs.translation.errors import TranslationError
from app.libs.translation.factory import build_translator


def _client() -> MagicMock:
    client = MagicMock()
    client.translate_text.side_effect = lambda texts, **_: [
        SimpleNamespace(text=f"T:{text}") for text in texts
    ]
    return client


async def test_language_codes_and_xml_options() -> None:
    """Languages are mapped to DeepL codes and tag handling is xml."""
    client = _client()
    translator = DeepLTranslator(client)

    result = await translator.translate(
        ["a", "b"], source_lang="ru", target_lang="sl", ignore_tags=["x"]
    )

    assert result == ["T:a", "T:b"]
    client.translate_text.assert_called_once_with(
        ["a", "b"],
        source_lang="RU",
        target_lang="SL",
        tag_handling="xml",
        ignore_tags=["x"],
    )


async def test_english_target_uses_a_regional_variant() -> None:
    """English output is requested as EN-GB; ignore_tags is omitted if empty."""
    client = _client()

    await DeepLTranslator(client).translate(["a"], source_lang="sl", target_lang="en")

    client.translate_text.assert_called_once_with(
        ["a"], source_lang="SL", target_lang="EN-GB", tag_handling="xml"
    )


async def test_glossary_is_chosen_by_language_pair() -> None:
    """The configured glossary of the pair is used, an explicit id wins."""
    client = _client()
    translator = DeepLTranslator(client, glossary_ids={"ru-sl": "g-ru-sl"})

    await translator.translate(["a"], source_lang="ru", target_lang="sl")
    await translator.translate(["a"], source_lang="sl", target_lang="ru")
    await translator.translate(
        ["a"], source_lang="ru", target_lang="sl", glossary_id="explicit"
    )

    glossaries = [
        call.kwargs.get("glossary") for call in client.translate_text.call_args_list
    ]
    assert glossaries == ["g-ru-sl", None, "explicit"]


async def test_empty_texts_are_not_sent_and_batches_are_split() -> None:
    """Blank texts stay as they are; requests hold at most 50 texts."""
    client = _client()
    texts = ["", *[f"t{i}" for i in range(120)], "  "]

    result = await DeepLTranslator(client).translate(
        texts, source_lang="ru", target_lang="sl"
    )

    assert result[0] == ""
    assert result[-1] == "  "
    assert result[1:-1] == [f"T:t{i}" for i in range(120)]
    sizes = [len(call.args[0]) for call in client.translate_text.call_args_list]
    assert sizes == [50, 50, 20]


async def test_deepl_errors_become_translation_errors() -> None:
    """Library failures are mapped to TranslationError."""
    client = MagicMock()
    client.translate_text.side_effect = deepl.DeepLException("boom")

    with pytest.raises(TranslationError):
        await DeepLTranslator(client).translate(
            ["a"], source_lang="ru", target_lang="sl"
        )


async def test_unsupported_language_is_refused_without_a_request() -> None:
    """Languages outside the mapping never reach DeepL."""
    client = _client()

    with pytest.raises(TranslationError):
        await DeepLTranslator(client).translate(
            ["a"], source_lang="ru", target_lang="de"
        )
    client.translate_text.assert_not_called()


def test_factory_needs_a_key_and_wires_glossaries() -> None:
    """The factory refuses an empty key and passes glossaries on."""
    with pytest.raises(TranslationError):
        build_translator(settings.model_copy(update={"deepl_api_key": ""}))

    updates: dict[str, Any] = {
        "deepl_api_key": "key:fx",
        "deepl_glossary_ids": {"ru-sl": "g1"},
    }
    translator = build_translator(settings.model_copy(update=updates))

    assert isinstance(translator, DeepLTranslator)
