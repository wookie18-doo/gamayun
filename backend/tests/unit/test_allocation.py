import random

import pytest

from app.services.planning.allocation import largest_remainder


def test_parts_always_sum_to_total() -> None:
    """The largest remainder method never loses or adds a task."""
    rng = random.Random(7)  # noqa: S311
    for _ in range(200):
        weights = [rng.randint(0, 100) for _ in range(rng.randint(1, 8))]
        total = rng.randint(0, 60)
        parts = largest_remainder(total, weights)
        if sum(weights) == 0:
            assert parts == [0] * len(weights)
        else:
            assert sum(parts) == total


def test_zero_weight_gets_nothing() -> None:
    """A subject with 0% stays out even when remainders are handed out."""
    assert largest_remainder(5, [0, 50, 50])[0] == 0


def test_spec_example_splits_twenty_tasks() -> None:
    """20 tasks over 50/25/10/10/5 give 10/5/2/2/1."""
    assert largest_remainder(20, [50, 25, 10, 10, 5]) == [10, 5, 2, 2, 1]


def test_ties_go_to_the_earlier_cell() -> None:
    """Equal remainders are resolved by position, so results are stable."""
    assert largest_remainder(2, [1, 1, 1]) == [1, 1, 0]


@pytest.mark.parametrize("total", [0, -3])
def test_nothing_to_split(total: int) -> None:
    """A non-positive total yields zeros."""
    assert largest_remainder(total, [1, 2]) == [0, 0]
