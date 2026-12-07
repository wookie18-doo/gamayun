import json
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class EvalCase:
    """A photo of a child's work with the task and the parent's decision."""

    photo: Path
    question: str
    answer: str
    parent_result: str


def load_cases(path: Path) -> list[EvalCase]:
    """
    Read an evaluation set from a JSON Lines file.

    Each line is ``{"photo": "...", "question": "...", "answer": "...",
    "parent_result": "done" | "not_done"}``; photo paths are relative to the file.

    :param path: dataset file.
    :raises ValueError: if a line is malformed.
    :return: the cases in file order.
    """
    cases: list[EvalCase] = []
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip() or line.startswith("#"):
            continue
        try:
            row = json.loads(line)
            result = row["parent_result"]
            if result not in {"done", "not_done"}:
                raise ValueError(result)
            cases.append(
                EvalCase(
                    photo=path.parent / row["photo"],
                    question=row["question"],
                    answer=str(row["answer"]),
                    parent_result=result,
                )
            )
        except (KeyError, ValueError, json.JSONDecodeError) as exc:
            raise ValueError(f"{path}:{number}: bad case") from exc
    return cases
