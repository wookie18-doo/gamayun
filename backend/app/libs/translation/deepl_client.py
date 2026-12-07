import asyncio
from collections.abc import Mapping, Sequence
from typing import Any

import deepl

from app.libs.translation.errors import TranslationError

_BATCH_SIZE = 50
_SOURCE_CODES = {"ru": "RU", "sl": "SL", "en": "EN"}
# DeepL wants a regional variant for English targets
_TARGET_CODES = {"ru": "RU", "sl": "SL", "en": "EN-GB"}


class DeepLTranslator:
    """Translator backed by the DeepL API."""

    def __init__(
        self,
        client: deepl.DeepLClient,
        *,
        glossary_ids: Mapping[str, str] | None = None,
    ) -> None:
        """
        Create the translator.

        :param client: ``deepl.DeepLClient`` (synchronous).
        :param glossary_ids: glossary ids by ``"<source>-<target>"`` pair.
        """
        self._client = client
        self._glossary_ids = dict(glossary_ids or {})

    async def translate(
        self,
        texts: Sequence[str],
        *,
        source_lang: str,
        target_lang: str,
        glossary_id: str | None = None,
        ignore_tags: Sequence[str] = (),
    ) -> list[str]:
        """
        Translate texts, keeping ignored tag content as it is.

        :param texts: texts to translate.
        :param source_lang: ISO 639-1 source language.
        :param target_lang: ISO 639-1 target language.
        :param glossary_id: glossary to apply; defaults to the configured
            one for the language pair.
        :param ignore_tags: XML tags whose content must stay untouched.
        :raises TranslationError: if a language is unsupported or DeepL fails.
        :return: one translation per text, in order.
        """
        try:
            source = _SOURCE_CODES[source_lang]
            target = _TARGET_CODES[target_lang]
        except KeyError as exc:
            raise TranslationError(f"unsupported language {exc.args[0]!r}") from exc
        glossary = glossary_id or self._glossary_ids.get(f"{source_lang}-{target_lang}")
        try:
            return await asyncio.to_thread(
                self._translate_sync,
                list(texts),
                source,
                target,
                glossary,
                list(ignore_tags),
            )
        except deepl.DeepLException as exc:
            raise TranslationError(f"DeepL request failed: {exc}") from exc

    def _translate_sync(
        self,
        texts: list[str],
        source: str,
        target: str,
        glossary: str | None,
        ignore_tags: list[str],
    ) -> list[str]:
        """
        Translate texts in batches with the blocking client.

        :param texts: texts to translate.
        :param source: DeepL source code.
        :param target: DeepL target code.
        :param glossary: glossary id or ``None``.
        :param ignore_tags: tags whose content is not translated.
        :return: translations in order; empty texts stay empty.
        """
        filled = [i for i, text in enumerate(texts) if text.strip()]
        result = list(texts)
        options: dict[str, Any] = {
            "source_lang": source,
            "target_lang": target,
            "tag_handling": "xml",
        }
        if ignore_tags:
            options["ignore_tags"] = ignore_tags
        if glossary:
            options["glossary"] = glossary
        # a failing batch discards the translations of earlier ones
        for start in range(0, len(filled), _BATCH_SIZE):
            chunk = filled[start : start + _BATCH_SIZE]
            answers = self._client.translate_text([texts[i] for i in chunk], **options)
            if len(answers) != len(chunk):
                raise TranslationError("DeepL returned a wrong number of texts")
            for index, answer in zip(chunk, answers, strict=True):
                result[index] = answer.text
        return result
