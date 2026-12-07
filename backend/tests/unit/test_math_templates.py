# ruff: noqa: S311, RUF001  # seeded Random and math signs are intentional
import ast
import itertools
import random
import re
from fractions import Fraction
from typing import Any

import pytest

from app.db.sql.models.enums import Language, Track
from app.services.subjects.math import MathModule
from app.services.subjects.math_check import check_assignment
from app.services.subjects.math_templates import (
    TEMPLATE_VARIANTS,
    TemplateDraft,
    generate_template,
    number_limit,
)

_GRADES = (2, 3, 4, 5)
_LEVELS = (1, 4, 7, 10)
_SEEDS = range(15)


def _evaluate(expr: str) -> Fraction:
    """Evaluate an arithmetic expression with exact fractions."""
    text = expr.replace("×", "*").replace("÷", "/").replace("−", "-")

    def walk(node: ast.AST) -> Fraction:
        if isinstance(node, ast.Expression):
            return walk(node.body)
        if isinstance(node, ast.Constant):
            return Fraction(node.value)
        assert isinstance(node, ast.BinOp)
        left, right = walk(node.left), walk(node.right)
        match node.op:
            case ast.Add():
                return left + right
            case ast.Sub():
                return left - right
            case ast.Mult():
                return left * right
            case ast.Div():
                return left / right
        raise AssertionError(f"unexpected operator {node.op}")

    return walk(ast.parse(text, mode="eval"))


def _cells(figure: dict[str, Any]) -> set[tuple[int, int]]:
    return {
        (r, c) for r, row in enumerate(figure["grid"]) for c, v in enumerate(row) if v
    }


def _perimeter(cells: set[tuple[int, int]]) -> int:
    sides = 0
    for r, c in cells:
        for nxt in ((r + 1, c), (r - 1, c), (r, c + 1), (r, c - 1)):
            sides += nxt not in cells
    return sides


def _make(kind: str, seed: int, grade: int = 3, level: int = 5, **kw: Any) -> Any:
    return generate_template(
        kind, random.Random(seed), grade, level, kw.pop("track", Track.REGULAR), **kw
    )


def _all_drafts(kind: str, variant: str | None = None) -> list[TemplateDraft]:
    return [
        generate_template(
            kind,
            random.Random(seed),
            grade,
            level,
            track,
            variant=variant,
        )
        for seed in _SEEDS
        for grade in _GRADES
        for level in _LEVELS
        for track in Track
    ]


def test_numeric_expression_variants_match_exact_evaluation() -> None:
    """Chain variants equal an independent evaluation of the printed expression."""
    for variant in ("chain", "chain_div"):
        for draft in _all_drafts("numeric", variant):
            expr = re.search(r"value of (.*)\.$", draft.question_skeleton)
            assert expr is not None
            assert _evaluate(expr[1]) == Fraction(draft.answer["value"])


def test_numeric_missing_number_is_the_only_solution() -> None:
    """The answer of a missing-number equation is found by brute force."""
    for seed in range(8):
        for grade in (2, 3):
            for level in _LEVELS:
                draft = _make("numeric", seed, grade, level, variant="missing")
                equation = re.search(r": (.*)\.$", draft.question_skeleton)
                assert equation is not None
                left, right = equation[1].split(" = ")
                bound = number_limit(grade, level, Track.REGULAR)
                solutions = [
                    x
                    for x in range(bound + 1)
                    if _evaluate(left.replace("□", f"({x})")) == _evaluate(right)
                ]
                assert solutions == [int(draft.answer["value"])]


def test_numeric_between_and_ordering_match_brute_force() -> None:
    """Counting between bounds and k-th smallest agree with direct computation."""
    for draft in _all_drafts("numeric", "between"):
        lo, hi = draft.params["lo"], draft.params["hi"]
        assert draft.answer["value"] == str(len(list(range(lo + 1, hi))))
    for draft in _all_drafts("numeric", "ordering"):
        values, k = draft.params["values"], draft.params["k"]
        assert len(set(values)) == len(values)
        assert draft.answer["value"] == str(sorted(values)[k - 1])


def test_expression_body_matches_answer() -> None:
    """The expression body evaluates to the stored integer answer."""
    for draft in _all_drafts("expression"):
        value = _evaluate(draft.body["expression"])
        assert value.denominator == 1
        assert value >= 0
        assert str(value) == draft.answer["value"]
        assert draft.body["expression"] in draft.question_skeleton


def test_expression_gets_longer_with_level() -> None:
    """Higher levels and the olympiad track add operations."""
    low = _make("expression", 1, 4, 1)
    high = _make("expression", 1, 4, 10, track=Track.OLYMPIAD)
    assert high.params["steps"] > low.params["steps"]


def test_combinatorics_matches_enumeration() -> None:
    """Every counting variant equals the size of the enumerated set."""
    for variant in TEMPLATE_VARIANTS["combinatorics"]:
        for draft in _all_drafts("combinatorics", variant):
            p = draft.params
            if variant == "outfits":
                count = len(
                    list(itertools.product(range(p["a"]), range(p["b"]), range(p["c"])))
                )
            elif variant == "handshakes":
                count = len(list(itertools.combinations(range(p["n"]), 2)))
            elif variant == "row":
                count = len(list(itertools.permutations(range(p["n"]))))
            elif variant == "podium":
                count = len(list(itertools.permutations(range(p["n"]), p["k"])))
            elif variant == "committee":
                count = len(list(itertools.combinations(range(p["n"]), p["k"])))
            else:
                count = sum(
                    abs(perm.index(0) - perm.index(1)) == 1
                    for perm in itertools.permutations(range(p["n"]))
                )
            assert draft.answer == {"value": count}


def test_combinatorics_variants_unlock_with_level() -> None:
    """Level 1 only offers the simplest counting problems."""
    seen = {_make("combinatorics", s, 3, 1).params["variant"] for s in range(60)}
    assert seen <= {"outfits", "handshakes"}


def test_geometry_matches_grid_enumeration() -> None:
    """Area, perimeter and square counts equal direct counting on the grid."""
    for variant in ("cut_rect", "staircase"):
        for draft in _all_drafts("geometry", variant):
            cells = _cells(draft.body["figure"])
            expected = (
                len(cells) if draft.params["ask"] == "area" else _perimeter(cells)
            )
            assert draft.answer["value"] == str(expected)
    for draft in _all_drafts("geometry", "squares"):
        rows, cols = draft.params["rows"], draft.params["cols"]
        squares = sum(
            1
            for k in range(1, min(rows, cols) + 1)
            for i in range(rows - k + 1)
            for j in range(cols - k + 1)
        )
        assert draft.answer["value"] == str(squares)


def test_geometry_units_follow_the_question() -> None:
    """Area answers carry cm2 and perimeters cm."""
    for draft in _all_drafts("geometry", "cut_rect"):
        unit = "cm2" if draft.params["ask"] == "area" else "cm"
        assert draft.answer["unit"] == unit


def test_partition_example_satisfies_its_own_constraints() -> None:
    """The stored example solution is valid for every generated task."""
    for variant in TEMPLATE_VARIANTS["partition"]:
        for draft in _all_drafts("partition", variant):
            body = draft.body
            assert check_assignment(
                body["cells"],
                body["parts"],
                body["constraints"],
                draft.answer["assignment"],
            )


@pytest.mark.parametrize(
    "kind", ["numeric", "expression", "combinatorics", "partition", "geometry"]
)
def test_same_seed_gives_same_task(kind: str) -> None:
    """A seed fully determines the draft; other seeds vary it."""
    first = _make(kind, 42, 4, 6)
    assert first == _make(kind, 42, 4, 6)
    assert len({repr(_make(kind, s, 4, 6)) for s in range(10)}) > 1


def test_templates_never_touch_the_global_random() -> None:
    """Generation draws only from the given Random instance."""
    random.seed(123)
    state = random.getstate()
    for kind in TEMPLATE_VARIANTS:
        _make(kind, 1, 3, 8)
    assert random.getstate() == state


@pytest.mark.parametrize("grade", _GRADES)
@pytest.mark.parametrize("track", list(Track))
def test_number_limit_grows_with_level(grade: int, track: Track) -> None:
    """The operand bound never shrinks as the level rises."""
    limits = [number_limit(grade, level, track) for level in range(1, 11)]
    assert limits == sorted(limits)
    assert limits[-1] > limits[0]


def test_number_limit_scales_with_grade_and_track() -> None:
    """Older grades and the olympiad track allow bigger numbers."""
    assert number_limit(5, 10, Track.REGULAR) > number_limit(2, 10, Track.REGULAR)
    assert number_limit(3, 5, Track.OLYMPIAD) > number_limit(3, 5, Track.REGULAR)


@pytest.mark.parametrize("language", list(Language))
def test_required_numbers_appear_in_every_skeleton(language: Language) -> None:
    """The plain skeleton keeps all numbers a story must keep."""
    for kind in ("numeric", "combinatorics", "geometry"):
        for seed in _SEEDS:
            draft = _make(kind, seed, 4, 7, language=language)
            for number in draft.required_numbers:
                assert re.search(rf"(?<!\d){number}(?!\d)", draft.question_skeleton)
            assert draft.solution_steps


def test_invalid_arguments_are_rejected() -> None:
    """Unknown kind, grade, level or variant raise ValueError."""
    rng = random.Random(0)
    with pytest.raises(ValueError, match="no template"):
        generate_template("logic", rng, 3, 3, Track.REGULAR)
    with pytest.raises(ValueError, match="grade"):
        generate_template("numeric", rng, 1, 3, Track.REGULAR)
    with pytest.raises(ValueError, match="level"):
        generate_template("numeric", rng, 3, 0, Track.REGULAR)
    with pytest.raises(ValueError, match="variant"):
        generate_template("numeric", rng, 3, 3, Track.REGULAR, variant="nope")


def test_math_module_kinds_cover_templates() -> None:
    """Every template kind is a kind of the math module."""
    assert set(TEMPLATE_VARIANTS) <= set(MathModule.kinds)
