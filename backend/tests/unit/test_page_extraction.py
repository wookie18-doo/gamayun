from typing import Any

import pytest

from app.services.content.extraction import FigureBox, PageExtraction


def _page(exercise: dict[str, Any]) -> PageExtraction:
    return PageExtraction.model_validate(
        {
            "page_kind": "exercises",
            "markdown_text": "t",
            "exercises": [
                {"text": "x", "task_type_code": "numeric", **exercise},
            ],
        }
    )


def test_figure_box_is_clamped_and_sorted() -> None:
    """Out-of-range and reversed corners are repaired."""
    box = FigureBox(x0=0.9, y0=1.4, x1=-0.2, y1=0.3)

    assert (box.x0, box.x1) == (0.0, 0.9)
    assert (box.y0, box.y1) == (0.3, 1.0)


@pytest.mark.parametrize(("raw", "expected"), [(0, 1), (99, 10), ("7", 7), (-3, 1)])
def test_level_is_clamped(raw: object, expected: int) -> None:
    """The level always lands in 1..10."""
    assert _page({"level": raw}).exercises[0].level == expected


def test_garbage_level_becomes_one() -> None:
    """A non-numeric level does not fail the page."""
    assert _page({"level": "hard"}).exercises[0].level == 1


def test_bad_figure_is_dropped_but_the_task_is_kept() -> None:
    """A malformed box loses only the figure."""
    page = _page({"figure": {"x0": "left", "y0": 0, "x1": 1, "y1": 1}})

    assert page.exercises[0].figure is None
    assert page.exercises[0].text == "x"


def test_valid_figure_is_kept() -> None:
    """A good box passes through."""
    page = _page({"figure": {"x0": 0.1, "y0": 0.2, "x1": 0.5, "y1": 0.6}})

    assert page.exercises[0].figure == FigureBox(x0=0.1, y0=0.2, x1=0.5, y1=0.6)
