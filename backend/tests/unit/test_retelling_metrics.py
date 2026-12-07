import math

import pytest

from app.libs.embeddings.similarity import cosine
from app.services.retelling.metrics import retelling_metrics, trigram_overlap


def test_cosine_basics() -> None:
    """Identical vectors give 1, orthogonal 0, opposite -1; zeros give 0."""
    assert cosine([1, 2, 3], [1, 2, 3]) == pytest.approx(1.0)
    assert cosine([1, 0], [0, 1]) == 0.0
    assert cosine([1, 0], [-1, 0]) == pytest.approx(-1.0)
    assert cosine([0, 0], [1, 1]) == 0.0
    assert cosine([1, 1], [1, 0]) == pytest.approx(1 / math.sqrt(2))
    with pytest.raises(ValueError, match="dimensions"):
        cosine([1], [1, 2])


def test_trigram_overlap_flags_word_for_word_retelling() -> None:
    """A copy scores 1, a paraphrase low, short or empty speech 0."""
    source = "Кот спал дома, а потом пошёл гулять в лес."
    assert trigram_overlap(source, source) == 1.0
    assert trigram_overlap(source, "Котик отдыхал в доме и затем отправился в лесок") == 0.0
    assert trigram_overlap(source, "кот спал") == 0.0
    assert trigram_overlap(source, "") == 0.0
    half = trigram_overlap(source, "Кот спал дома, а потом убежал далеко")
    assert 0 < half < 1


def test_metrics_mark_sentences_below_the_threshold() -> None:
    """A source sentence nothing in the retelling resembles is missed."""
    metrics = retelling_metrics(
        [1.0, 1.0],
        [[1.0, 0.0], [0.0, 1.0]],
        [1.0, 0.0],
        [[1.0, 0.0]],
        source_text="а б в",
        transcript_text="а б в",
        threshold=0.6,
    )
    assert metrics.coverage == [1.0, 0.0]
    assert metrics.missed == [1]
    assert metrics.similarity == pytest.approx(1 / math.sqrt(2))
    assert metrics.verbatim_ratio == 1.0


def test_metrics_without_spoken_sentences_miss_everything() -> None:
    """No transcript sentences means zero coverage everywhere."""
    metrics = retelling_metrics(
        [1.0],
        [[1.0], [1.0]],
        [1.0],
        [],
        source_text="",
        transcript_text="",
        threshold=0.5,
    )
    assert metrics.coverage == [0.0, 0.0]
    assert metrics.missed == [0, 1]
