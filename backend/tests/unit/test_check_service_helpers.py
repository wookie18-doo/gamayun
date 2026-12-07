from app.services.checking.check_service import _answer_format
from app.services.subjects.math_check import PARTITION_ANSWER_FORMAT


def test_partition_tasks_get_the_canonical_answer_format() -> None:
    """The vision model is told how to write a partition answer; others keep the type."""
    assert _answer_format("partition") == PARTITION_ANSWER_FORMAT
    assert _answer_format("numeric") == "numeric"
