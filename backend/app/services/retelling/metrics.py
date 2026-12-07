import re
from collections.abc import Sequence
from dataclasses import dataclass

from app.libs.embeddings.similarity import cosine

_WORD = re.compile(r"\w+", re.UNICODE)
_NGRAM = 3


@dataclass(frozen=True)
class RetellMetrics:
    """How a retelling compares with its source text."""

    similarity: float
    coverage: list[float]
    missed: list[int]
    verbatim_ratio: float


def trigram_overlap(source: str, transcript: str) -> float:
    """
    Measure how much of the retelling is copied from the source word for word.

    :param source: source text.
    :param transcript: transcript of the retelling.
    :return: share of the transcript's word 3-grams found in the source, 0 to 1.
    """
    spoken = _ngrams(transcript)
    if not spoken:
        return 0.0
    original = set(_ngrams(source))
    return sum(gram in original for gram in spoken) / len(spoken)


def retelling_metrics(
    source_full: Sequence[float],
    source_sentences: Sequence[Sequence[float]],
    transcript_full: Sequence[float],
    transcript_sentences: Sequence[Sequence[float]],
    *,
    source_text: str,
    transcript_text: str,
    threshold: float,
) -> RetellMetrics:
    """
    Compare a retelling with its source by meaning.

    :param source_full: embedding of the whole source text.
    :param source_sentences: embeddings of the source sentences.
    :param transcript_full: embedding of the whole transcript.
    :param transcript_sentences: embeddings of the transcript sentences.
    :param source_text: the source text, for the word-for-word share.
    :param transcript_text: the transcript, for the word-for-word share.
    :param threshold: coverage below which a source sentence counts as missed.
    :return: overall similarity, coverage per source sentence, missed sentence
        indexes and the verbatim share.
    """
    coverage = [
        max((cosine(sentence, spoken) for spoken in transcript_sentences), default=0.0)
        for sentence in source_sentences
    ]
    return RetellMetrics(
        similarity=cosine(source_full, transcript_full),
        coverage=coverage,
        missed=[index for index, value in enumerate(coverage) if value < threshold],
        verbatim_ratio=trigram_overlap(source_text, transcript_text),
    )


def _ngrams(text: str) -> list[tuple[str, ...]]:
    words = [word.lower() for word in _WORD.findall(text)]
    return [tuple(words[i : i + _NGRAM]) for i in range(len(words) - _NGRAM + 1)]
