import re
from collections.abc import Sequence
from functools import lru_cache

from loguru import logger

from app.libs.language.protocol import SentenceSplitter

_BOUNDARY = re.compile(r"(?<=[.!?…])\s+(?=[\"«„(]?[A-ZА-ЯЁČŠŽ0-9])")


class RegexSplitter:
    """Language-neutral splitter: sentence ends followed by a capital letter."""

    def split(self, text: str) -> Sequence[str]:
        """
        Split a text at sentence ends.

        :param text: text to split.
        :return: sentences in order.
        """
        return [part.strip() for part in _BOUNDARY.split(text) if part.strip()]


class ClasslaSplitter:
    """Slovene sentence splitter on CLASSLA's tokenizer."""

    def __init__(self) -> None:
        import classla

        self._pipeline = classla.Pipeline("sl", processors="tokenize", use_gpu=False)

    def split(self, text: str) -> Sequence[str]:
        """
        Split a Slovene text into sentences.

        :param text: text to split.
        :return: sentences in order.
        """
        document = self._pipeline(text)
        return [
            " ".join(token.text for token in sentence.tokens)
            for sentence in document.sentences
        ]


@lru_cache(maxsize=8)
def build_splitter(language: str) -> SentenceSplitter:
    """
    Pick the sentence splitter of a language.

    Slovene needs the CLASSLA models; without them the regex splitter is used.

    :param language: language code.
    :return: splitter.
    """
    if language == "ru":
        from app.libs.language.ru import RazdelSplitter

        return RazdelSplitter()
    if language == "sl":
        try:
            return ClasslaSplitter()
        except Exception:
            logger.warning("CLASSLA is not available, using the regex splitter")
    return RegexSplitter()
