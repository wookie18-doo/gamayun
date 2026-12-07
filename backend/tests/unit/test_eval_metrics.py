import json
from pathlib import Path

import pytest

from tests.evals.loader import load_cases
from tests.evals.metrics import EvalRecord, agrees, evaluate


def test_agreement_rules() -> None:
    """Correct meets done, incorrect meets not done; the rest disagrees."""
    assert agrees(EvalRecord("correct", 0.9, "done")) is True
    assert agrees(EvalRecord("incorrect", 0.9, "not_done")) is True
    assert agrees(EvalRecord("correct", 0.9, "not_done")) is False
    assert agrees(EvalRecord("unreadable", None, "done")) is False


def test_threshold_report_counts_coverage_agreement_and_wrong_closures() -> None:
    """Higher thresholds accept fewer verdicts; a wrong 'incorrect' is a wrong closure."""
    records = [
        EvalRecord("correct", 0.95, "done"),
        EvalRecord("correct", 0.65, "done"),
        EvalRecord("incorrect", 0.9, "done"),
        EvalRecord("incorrect", 0.55, "not_done"),
        EvalRecord("unreadable", None, "done"),
    ]
    low, mid, high = evaluate(records, [0.5, 0.8, 0.95])
    assert (low.accepted, low.agreement, low.wrong_closed) == (4, 0.75, 1)
    assert low.coverage == pytest.approx(0.8)
    assert (mid.accepted, mid.agreement, mid.wrong_closed) == (2, 0.5, 1)
    assert (high.accepted, high.agreement, high.wrong_closed) == (1, 1.0, 0)
    assert evaluate([], [0.5])[0].coverage == 0.0


def test_loader_reads_cases_and_rejects_bad_lines(tmp_path: Path) -> None:
    """Photo paths are relative to the file; a bad line names its number."""
    path = tmp_path / "cases.jsonl"
    path.write_text(
        "# comment\n"
        + json.dumps(
            {"photo": "a.jpg", "question": "2+3", "answer": 5, "parent_result": "done"}
        )
        + "\n\n",
        encoding="utf-8",
    )
    [case] = load_cases(path)
    assert case.photo == tmp_path / "a.jpg"
    assert (case.question, case.answer, case.parent_result) == ("2+3", "5", "done")
    path.write_text('{"photo": "a.jpg"}\n', encoding="utf-8")
    with pytest.raises(ValueError, match=":1:"):
        load_cases(path)
    path.write_text(
        json.dumps({"photo": "a", "question": "q", "answer": 1, "parent_result": "maybe"})
        + "\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="bad case"):
        load_cases(path)
