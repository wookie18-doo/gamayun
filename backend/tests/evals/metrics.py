from collections.abc import Iterable, Sequence
from dataclasses import dataclass

DEFAULT_THRESHOLDS = (0.5, 0.6, 0.7, 0.8, 0.9, 0.95)


@dataclass(frozen=True)
class EvalRecord:
    """One AI verdict next to the parent's decision on the same task."""

    ai_result: str
    confidence: float | None
    parent_result: str


@dataclass(frozen=True)
class ThresholdReport:
    """What auto-confirming verdicts above a confidence threshold would do."""

    threshold: float
    accepted: int
    coverage: float
    agreement: float
    wrong_closed: int


def agrees(record: EvalRecord) -> bool:
    """
    Tell whether the AI verdict matches the parent's decision.

    :param record: the pair.
    :return: True if ``correct`` meets ``done`` or ``incorrect`` meets ``not_done``.
    """
    return (record.ai_result, record.parent_result) in {
        ("correct", "done"),
        ("incorrect", "not_done"),
    }


def evaluate(
    records: Sequence[EvalRecord], thresholds: Iterable[float] = DEFAULT_THRESHOLDS
) -> list[ThresholdReport]:
    """
    Measure the AI verdicts against the parent at several confidence thresholds.

    Only verdicts with a confidence at or above the threshold would be shown to
    the child without the parent; ``wrong_closed`` counts the accepted ones
    whose "not done" the parent would have overturned: tasks closed by mistake.

    :param records: AI verdicts with the parent's decisions.
    :param thresholds: confidence thresholds to try.
    :return: one report per threshold.
    """
    usable = [item for item in records if item.ai_result in {"correct", "incorrect"}]
    reports: list[ThresholdReport] = []
    for threshold in thresholds:
        accepted = [
            item
            for item in usable
            if item.confidence is not None and item.confidence >= threshold
        ]
        matching = sum(agrees(item) for item in accepted)
        wrong_closed = sum(
            item.ai_result == "incorrect" and item.parent_result == "done"
            for item in accepted
        )
        reports.append(
            ThresholdReport(
                threshold=threshold,
                accepted=len(accepted),
                coverage=len(accepted) / len(records) if records else 0.0,
                agreement=matching / len(accepted) if accepted else 0.0,
                wrong_closed=wrong_closed,
            )
        )
    return reports
