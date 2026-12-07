from collections.abc import Sequence
from typing import Protocol


class Translator(Protocol):
    """Translates texts between languages."""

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
        Translate texts.

        :param texts: texts to translate; may contain XML tags.
        :param source_lang: ISO 639-1 source language, e.g. ``ru``.
        :param target_lang: ISO 639-1 target language, e.g. ``sl``.
        :param glossary_id: glossary to apply; ``None`` picks the default.
        :param ignore_tags: XML tags whose content must stay untouched.
        :return: one translation per text, in order.
        """
