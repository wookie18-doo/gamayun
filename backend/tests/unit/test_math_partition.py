# ruff: noqa: S311  # seeded Random for reproducible templates
import itertools
import random
from typing import Any

import pytest

from app.db.sql.models.enums import Track
from app.services.subjects.math_check import (
    check_assignment,
    format_assignment,
    parse_assignment,
    validate_partition,
)
from app.services.subjects.math_templates import generate_template

_RECT = {
    "cells": [[1, 1, 1], [1, 1, 1]],
    "parts": 2,
    "constraints": [{"type": "equal_area"}, {"type": "connected"}],
}
_STORED = "1 1 1 / 2 2 2"


def _connected(cells: set[tuple[int, int]]) -> bool:
    start = next(iter(cells))
    seen, stack = {start}, [start]
    while stack:
        r, c = stack.pop()
        for nxt in ((r + 1, c), (r - 1, c), (r, c + 1), (r, c - 1)):
            if nxt in cells and nxt not in seen:
                seen.add(nxt)
                stack.append(nxt)
    return seen == cells


def test_stored_example_is_valid() -> None:
    """The stored example passes the validator."""
    assert validate_partition(_RECT, _STORED) == "valid"


@pytest.mark.parametrize("text", ["1 1 2 / 1 2 2", "1 2 2 / 1 1 2", "2 2 2 / 1 1 1"])
def test_other_valid_variants_are_accepted(text: str) -> None:
    """Variants other than the stored one, and relabelled ones, are valid."""
    assert validate_partition(_RECT, text) == "valid"


@pytest.mark.parametrize(
    "text",
    [
        "1 1 1 / 1 2 2",
        "1 2 1 / 2 1 2",
        "1 1 1 / 1 1 1",
        "1 1 3 / 1 3 3",
        "1 1 0 / 2 2 2",
    ],
)
def test_invalid_assignments_are_rejected(text: str) -> None:
    """Unequal, disconnected, missing-part, out-of-range and hole-breaking."""
    assert validate_partition(_RECT, text) == "invalid"


@pytest.mark.parametrize(
    "text", ["", "hello", "1 1 / 2 2", "1 1 1 / 2 2", "1 1 a / 2 2 2", "///"]
)
def test_unparsable_answers(text: str) -> None:
    """Garbage and wrong shapes are unparsable, never invalid."""
    assert validate_partition(_RECT, text) == "unparsable"


def test_unknown_constraint_is_unparsable() -> None:
    """A constraint the validator does not know cannot be judged."""
    body = {**_RECT, "constraints": [{"type": "symmetric"}]}
    assert validate_partition(body, _STORED) == "unparsable"


@pytest.mark.parametrize(
    "text", ["1 1 2 / 1 2 2", "112/122", "112\n122", "1 1 2 | 1 2 2", "1,1,2 / 1,2,2"]
)
def test_input_formats_parse_identically(text: str) -> None:
    """Separators and compact digit rows give the same grid."""
    assert parse_assignment(text) == [[1, 1, 2], [1, 2, 2]]


def test_format_round_trip() -> None:
    """The canonical form parses back to the same grid."""
    grid = [[1, 0, 2], [1, 2, 2]]
    assert format_assignment(grid) == "1 0 2 / 1 2 2"
    assert parse_assignment(format_assignment(grid)) == grid


def test_holes_must_stay_holes() -> None:
    """Holes are 0 (or a dash); present cells need a part."""
    body = {
        "cells": [[1, 1, 0, 0], [1, 1, 1, 1]],
        "parts": 2,
        "constraints": [{"type": "equal_area"}, {"type": "connected"}],
    }
    assert validate_partition(body, "1 1 0 0 / 1 2 2 2") == "valid"
    assert validate_partition(body, "1 1 - - / 1 2 2 2") == "valid"
    assert validate_partition(body, "1 1 2 0 / 1 2 2 2") == "invalid"
    assert validate_partition(body, "1 1 0 0 / 1 2 2 0") == "invalid"


def test_sum_each_accepts_any_variant() -> None:
    """Equal sums with connected parts: both cuts of the board are valid."""
    body = {
        "cells": [[2, 3], [3, 2]],
        "parts": 2,
        "constraints": [{"type": "connected"}, {"type": "sum_each", "value": 5}],
    }
    assert validate_partition(body, "1 1 / 2 2") == "valid"
    assert validate_partition(body, "1 2 / 1 2") == "valid"
    assert validate_partition(body, "1 2 / 2 1") == "invalid"
    assert validate_partition(body, "1 1 / 1 2") == "invalid"


def test_validator_matches_independent_brute_force() -> None:
    """All labelings of a 2x3 board agree with a separate implementation."""
    valid_by_validator = set()
    valid_by_hand = set()
    for labels in itertools.product((1, 2), repeat=6):
        grid = [list(labels[:3]), list(labels[3:])]
        cells = {
            part: {(r, c) for r in range(2) for c in range(3) if grid[r][c] == part}
            for part in (1, 2)
        }
        if validate_partition(_RECT, format_assignment(grid)) == "valid":
            valid_by_validator.add(labels)
        if (
            len(cells[1]) == len(cells[2]) == 3
            and _connected(cells[1])
            and _connected(cells[2])
        ):
            valid_by_hand.add(labels)
    assert valid_by_validator == valid_by_hand
    assert len(valid_by_hand) == 2 * 3


def _drafts(variant: str) -> list[Any]:
    return [
        generate_template(
            "partition", random.Random(seed), 3, level, track, variant=variant
        )
        for seed in range(10)
        for level in (1, 5, 10)
        for track in Track
    ]


@pytest.mark.parametrize("variant", ["cut", "sums"])
def test_generated_example_passes_the_validator(variant: str) -> None:
    """The text form of every stored example is accepted."""
    for draft in _drafts(variant):
        text = format_assignment(draft.answer["assignment"])
        assert validate_partition(draft.body, text) == "valid"


@pytest.mark.parametrize("variant", ["cut", "sums"])
def test_moving_one_cell_breaks_a_generated_example(variant: str) -> None:
    """Both constraints are tight: moving a cell to another part is invalid."""
    for draft in _drafts(variant):
        grid = [list(row) for row in draft.answer["assignment"]]
        r, c = next(
            (r, c) for r, row in enumerate(grid) for c, v in enumerate(row) if v == 1
        )
        grid[r][c] = 2
        body = draft.body
        assert not check_assignment(
            body["cells"], body["parts"], body["constraints"], grid
        )
