"""Deterministic generators of math tasks: numbers and answers by code."""
# ruff: noqa: RUF001, RUF002  # Cyrillic text and math signs are intentional

import math
import random
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from app.db.sql.models.enums import Language, Track
from app.services.subjects.math_check import check_assignment, format_assignment

_CAPS = {2: 100, 3: 1000, 4: 10000, 5: 100000}
_VALUE_CAP = 10**6


@dataclass(frozen=True)
class TemplateDraft:
    """A task computed by code; the LLM only wraps it into a story."""

    kind: str
    params: dict[str, Any]
    answer: dict[str, Any]
    solution_steps: list[str]
    question_skeleton: str
    body: dict[str, Any] = field(default_factory=dict)
    required_numbers: tuple[str, ...] = ()


@dataclass(frozen=True)
class _Node:
    """A subexpression: text, exact value, precedence and evaluation trail."""

    text: str
    value: int
    prec: int
    steps: tuple[str, ...] = ()


@dataclass(frozen=True)
class _Spec:
    """Parameters shared by all template builders."""

    grade: int
    level: int
    track: Track
    lang: Language
    variant: str | None

    def unpack(self) -> tuple[int, int, Track, Language, str | None]:
        """
        Spread the fields.

        :return: grade, level, track, language and variant.
        """
        return self.grade, self.level, self.track, self.lang, self.variant


def number_limit(grade: int, level: int, track: Track) -> int:
    """
    Upper bound of the operands of a task.

    :param grade: school grade, 2..5.
    :param level: difficulty, 1..10.
    :param track: regular or olympiad.
    :return: the largest operand allowed; never decreases with the level.
    """
    limit = max(10, _CAPS[_check_grade(grade)] * level // 40)
    return limit * 2 if track == Track.OLYMPIAD else limit


def generate_template(
    kind: str,
    rng: random.Random,
    grade: int,
    level: int,
    track: Track,
    *,
    language: Language = Language.EN,
    variant: str | None = None,
) -> TemplateDraft:
    """
    Compute a task of a template kind.

    :param kind: ``numeric``, ``expression``, ``combinatorics``,
        ``partition`` or ``geometry``.
    :param rng: source of randomness; the global one is never used.
    :param grade: school grade, 2..5.
    :param level: difficulty, 1..10.
    :param track: regular or olympiad.
    :param language: language of the question skeleton.
    :param variant: one of ``TEMPLATE_VARIANTS[kind]``; random if ``None``.
    :raises ValueError: on an unknown kind, variant or out-of-range level.
    :return: the computed draft.
    """
    if kind not in _BUILDERS:
        raise ValueError(f"no template for kind {kind!r}")
    if not 1 <= level <= 10:
        raise ValueError("level must be 1..10")
    _check_grade(grade)
    if variant is not None and variant not in TEMPLATE_VARIANTS[kind]:
        raise ValueError(f"unknown variant {variant!r} of {kind!r}")
    spec = _Spec(grade, level, track, language, variant)
    return _BUILDERS[kind](rng, spec)


def _check_grade(grade: int) -> int:
    """
    Validate a grade.

    :param grade: school grade.
    :raises ValueError: outside 2..5.
    :return: the grade.
    """
    if grade not in _CAPS:
        raise ValueError("grade must be 2..5")
    return grade


def _t(lang: Language, ru: str, sl: str, en: str) -> str:
    """
    Pick a phrase by language.

    :param lang: language.
    :param ru: Russian phrase.
    :param sl: Slovene phrase.
    :param en: English phrase.
    :return: the phrase.
    """
    return {Language.RU: ru, Language.SL: sl}.get(lang, en)


def _pick(rng: random.Random, variant: str | None, options: list[str]) -> str:
    """
    Choose a variant.

    :param rng: randomness.
    :param variant: forced variant or ``None``.
    :param options: variants allowed by the level.
    :return: the variant.
    """
    return variant if variant is not None else rng.choice(options)


def _steps(level: int, track: Track) -> int:
    """
    Number of operations in a chain.

    :param level: difficulty.
    :param track: track.
    :return: operations count, at least 2.
    """
    return 2 + level // 4 + (1 if track == Track.OLYMPIAD else 0)


def _mult_cap(level: int) -> int:
    """
    Upper bound of small multipliers and divisors.

    :param level: difficulty.
    :return: bound between 4 and 12.
    """
    return min(12, 3 + level)


def _numbers(*values: int) -> tuple[str, ...]:
    """
    Stringify the numbers a story has to keep.

    :param values: integers.
    :return: unique strings in order.
    """
    return tuple(dict.fromkeys(str(v) for v in values))


def _numeric(rng: random.Random, spec: _Spec) -> TemplateDraft:
    """
    Build an arithmetic word problem with one numeric answer.

    :param rng: randomness.
    :param spec: grade, level, track, language and forced variant.
    :return: the draft.
    """
    grade, level, track, lang, variant = spec.unpack()
    options = ["chain", "missing", "between", "ordering"]
    if grade >= 3 and level >= 4:
        options.append("chain_div")
    chosen = _pick(rng, variant, options)
    lim = number_limit(grade, level, track)
    builder = {
        "chain": _numeric_chain,
        "chain_div": _numeric_chain_div,
        "missing": _numeric_missing,
        "between": _numeric_between,
        "ordering": _numeric_ordering,
    }[chosen]
    return builder(rng, lim, level, lang)


def _numeric_chain(
    rng: random.Random, lim: int, level: int, lang: Language
) -> TemplateDraft:
    """
    Build ``(a + b) * c - d``.

    :param rng: randomness.
    :param lim: operand limit.
    :param level: difficulty.
    :param lang: skeleton language.
    :return: the draft.
    """
    a, b = rng.randint(2, lim), rng.randint(2, lim)
    c = rng.randint(2, _mult_cap(level))
    total = (a + b) * c
    d = rng.randint(1, total - 1)
    expr = f"({a} + {b}) × {c} − {d}"
    answer = total - d
    return TemplateDraft(
        kind="numeric",
        params={"variant": "chain", "a": a, "b": b, "c": c, "d": d},
        answer={"value": str(answer)},
        solution_steps=[
            f"{a} + {b} = {a + b}",
            f"{a + b} × {c} = {total}",
            f"{total} − {d} = {answer}",
        ],
        question_skeleton=_t(
            lang,
            f"Найдите значение выражения {expr}.",
            f"Izračunaj vrednost izraza {expr}.",
            f"Find the value of {expr}.",
        ),
        required_numbers=_numbers(a, b, c, d),
    )


def _numeric_chain_div(
    rng: random.Random, lim: int, level: int, lang: Language
) -> TemplateDraft:
    """
    Build ``(a + b) / e + d`` with an exact division.

    :param rng: randomness.
    :param lim: operand limit.
    :param level: difficulty.
    :param lang: skeleton language.
    :return: the draft.
    """
    e = rng.randint(2, _mult_cap(level))
    k = rng.randint(2, max(2, lim // e))
    a = rng.randint(1, e * k - 1)
    b = e * k - a
    d = rng.randint(1, lim)
    expr = f"({a} + {b}) ÷ {e} + {d}"
    return TemplateDraft(
        kind="numeric",
        params={"variant": "chain_div", "a": a, "b": b, "e": e, "d": d},
        answer={"value": str(k + d)},
        solution_steps=[
            f"{a} + {b} = {e * k}",
            f"{e * k} ÷ {e} = {k}",
            f"{k} + {d} = {k + d}",
        ],
        question_skeleton=_t(
            lang,
            f"Найдите значение выражения {expr}.",
            f"Izračunaj vrednost izraza {expr}.",
            f"Find the value of {expr}.",
        ),
        required_numbers=_numbers(a, b, e, d),
    )


def _numeric_missing(
    rng: random.Random, lim: int, level: int, lang: Language
) -> TemplateDraft:
    """
    Build an equation with a missing number.

    :param rng: randomness.
    :param lim: operand limit.
    :param level: difficulty.
    :param lang: skeleton language.
    :return: the draft.
    """
    form = rng.choice(["add", "sub", "mul"])
    x = rng.randint(2, lim)
    if form == "add":
        a = rng.randint(2, lim)
        equation, shown = f"{a} + □ = {a + x}", (a, a + x)
        step = f"{a + x} − {a} = {x}"
    elif form == "sub":
        c = rng.randint(2, lim)
        equation, shown = f"{x + c} − □ = {c}", (x + c, c)
        step = f"{x + c} − {c} = {x}"
    else:
        b = rng.randint(2, _mult_cap(level))
        equation, shown = f"□ × {b} = {x * b}", (b, x * b)
        step = f"{x * b} ÷ {b} = {x}"
    return TemplateDraft(
        kind="numeric",
        params={"variant": "missing", "form": form, "x": x},
        answer={"value": str(x)},
        solution_steps=[step],
        question_skeleton=_t(
            lang,
            f"Найдите пропущенное число: {equation}.",
            f"Poišči manjkajoče število: {equation}.",
            f"Find the missing number: {equation}.",
        ),
        required_numbers=_numbers(*shown),
    )


def _numeric_between(
    rng: random.Random, lim: int, level: int, lang: Language
) -> TemplateDraft:
    """
    Count whole numbers strictly between two bounds.

    :param rng: randomness.
    :param lim: operand limit.
    :param level: difficulty.
    :param lang: skeleton language.
    :return: the draft.
    """
    lo = rng.randint(1, lim)
    hi = lo + rng.randint(3, max(3, lim))
    return TemplateDraft(
        kind="numeric",
        params={"variant": "between", "lo": lo, "hi": hi},
        answer={"value": str(hi - lo - 1)},
        solution_steps=[f"{hi} − {lo} − 1 = {hi - lo - 1}"],
        question_skeleton=_t(
            lang,
            f"Сколько натуральных чисел больше {lo} и меньше {hi}?",
            f"Koliko naravnih števil je večjih od {lo} in manjših od {hi}?",
            f"How many whole numbers are greater than {lo} and less than {hi}?",
        ),
        required_numbers=_numbers(lo, hi),
    )


def _numeric_ordering(
    rng: random.Random, lim: int, level: int, lang: Language
) -> TemplateDraft:
    """
    Ask for the k-th smallest of several numbers.

    :param rng: randomness.
    :param lim: operand limit.
    :param level: difficulty.
    :param lang: skeleton language.
    :return: the draft.
    """
    count = min(3 + level // 3, 6)
    values = rng.sample(range(1, max(lim, count * 2) + 1), count)
    k = rng.randint(1, count)
    answer = sorted(values)[k - 1]
    listed = ", ".join(str(v) for v in values)
    return TemplateDraft(
        kind="numeric",
        params={"variant": "ordering", "values": values, "k": k},
        answer={"value": str(answer)},
        solution_steps=[
            ", ".join(str(v) for v in sorted(values)),
            f"#{k}: {answer}",
        ],
        question_skeleton=_t(
            lang,
            f"Числа {listed} расставили по возрастанию. "
            f"Какое число стоит на месте {k}?",
            f"Števila {listed} razvrstimo naraščajoče. Katero število je na mestu {k}?",
            f"The numbers {listed} are put in ascending order. "
            f"Which number is in place {k}?",
        ),
        required_numbers=_numbers(*values),
    )


def _expression(rng: random.Random, spec: _Spec) -> TemplateDraft:
    """
    Build an integer expression with brackets.

    :param rng: randomness.
    :param spec: grade, level, track, language and forced variant.
    :return: the draft.
    """
    grade, level, track, lang, _ = spec.unpack()
    lim = number_limit(grade, level, track)
    steps = _steps(level, track)
    if steps >= 4:
        first = _chain(rng, lim, level, steps // 2)
        second = _chain(rng, lim, level, steps - steps // 2)
        node = _join(
            first, second, "+" if first.value < second.value else rng.choice("+−")
        )
    else:
        node = _chain(rng, lim, level, steps)
    return TemplateDraft(
        kind="expression",
        params={"steps": steps, "lim": lim},
        answer={"value": str(node.value)},
        solution_steps=list(node.steps),
        question_skeleton=_t(
            lang,
            f"Найдите значение выражения {node.text}.",
            f"Izračunaj vrednost izraza {node.text}.",
            f"Find the value of {node.text}.",
        ),
        body={"expression": node.text},
    )


def _chain(rng: random.Random, lim: int, level: int, steps: int) -> _Node:
    """
    Grow an expression one operation at a time.

    :param rng: randomness.
    :param lim: operand limit.
    :param level: difficulty.
    :param steps: operations to add.
    :return: the expression.
    """
    first = rng.randint(2, lim)
    node = _Node(str(first), first, 3)
    for _ in range(steps):
        op = rng.choice(["+", "−", "×", "÷"])
        node = _extend(rng, node, op, lim, level)
    return node


def _extend(rng: random.Random, node: _Node, op: str, lim: int, level: int) -> _Node:
    """
    Apply one operation with a fresh operand, falling back to ``+``.

    :param rng: randomness.
    :param node: current expression.
    :param op: wanted operation.
    :param lim: operand limit.
    :param level: difficulty.
    :return: the extended expression.
    """
    v = node.value
    if op == "×" and v * 2 <= _VALUE_CAP:
        n = rng.randint(2, min(_mult_cap(level), _VALUE_CAP // max(v, 1)))
        leaf = _Node(str(n), n, 3)
        first = rng.random() < 0.5
        return _join(leaf, node, op) if first else _join(node, leaf, op)
    if op == "÷":
        divisors = [d for d in range(2, _mult_cap(level) + 1) if v and v % d == 0]
        if divisors:
            n = rng.choice(divisors)
            return _join(node, _Node(str(n), n, 3), op)
    if op == "−" and v >= 1:
        n = rng.randint(1, v)
        return _join(node, _Node(str(n), n, 3), op)
    n = rng.randint(1, lim)
    leaf = _Node(str(n), n, 3)
    return _join(leaf, node, "+") if rng.random() < 0.5 else _join(node, leaf, "+")


def _join(left: _Node, right: _Node, op: str) -> _Node:
    """
    Combine two subexpressions, adding brackets where precedence needs them.

    :param left: left operand.
    :param right: right operand.
    :param op: one of ``+ − × ÷``; the caller guarantees an integer result.
    :return: the combined expression.
    """
    prec = 1 if op in "+−" else 2
    strict_right = op in "−÷"
    lt = f"({left.text})" if left.prec < prec else left.text
    right_wrap = right.prec <= prec if strict_right else right.prec < prec
    rt = f"({right.text})" if right_wrap else right.text
    value = {
        "+": left.value + right.value,
        "−": left.value - right.value,
        "×": left.value * right.value,
        "÷": left.value // right.value if right.value else 0,
    }[op]
    text = f"{lt} {op} {rt}"
    return _Node(text, value, prec, (*left.steps, *right.steps, f"{text} = {value}"))


def _combinatorics(rng: random.Random, spec: _Spec) -> TemplateDraft:
    """
    Build a small counting problem.

    :param rng: randomness.
    :param spec: grade, level, track, language and forced variant.
    :return: the draft.
    """
    _, level, track, lang, variant = spec.unpack()
    options = ["outfits", "handshakes"]
    if level >= 3:
        options += ["row", "podium"]
    if level >= 5:
        options.append("committee")
    if track == Track.OLYMPIAD and level >= 4:
        options.append("adjacent")
    chosen = _pick(rng, variant, options)
    top = 3 + level // 2
    return _COMBINATORICS[chosen](rng, top, lang)


def _comb_outfits(rng: random.Random, top: int, lang: Language) -> TemplateDraft:
    """
    Count outfits from shirts, trousers and hats.

    :param rng: randomness.
    :param top: size bound.
    :param lang: skeleton language.
    :return: the draft.
    """
    a, b, c = rng.randint(2, top), rng.randint(2, top), rng.randint(1, 3)
    return TemplateDraft(
        kind="combinatorics",
        params={"variant": "outfits", "a": a, "b": b, "c": c},
        answer={"value": a * b * c},
        solution_steps=[f"{a} × {b} × {c} = {a * b * c}"],
        question_skeleton=_t(
            lang,
            f"У Миши {a} футболок, {b} пар штанов и {c} шапок. "
            "Сколько разных комплектов одежды он может составить?",
            f"Miha ima {a} majic, {b} hlač in {c} kap. "
            "Koliko različnih oblek lahko sestavi?",
            f"Misha has {a} shirts, {b} pairs of trousers and {c} hats. "
            "How many different outfits can he make?",
        ),
        required_numbers=_numbers(a, b, c),
    )


def _comb_handshakes(rng: random.Random, top: int, lang: Language) -> TemplateDraft:
    """
    Count handshakes of friends meeting once.

    :param rng: randomness.
    :param top: size bound.
    :param lang: skeleton language.
    :return: the draft.
    """
    n = rng.randint(3, top + 2)
    return TemplateDraft(
        kind="combinatorics",
        params={"variant": "handshakes", "n": n},
        answer={"value": math.comb(n, 2)},
        solution_steps=[f"{n} × {n - 1} ÷ 2 = {math.comb(n, 2)}"],
        question_skeleton=_t(
            lang,
            f"{n} друзей встретились, и каждый пожал руку каждому. "
            "Сколько всего было рукопожатий?",
            f"Srečalo se je {n} prijateljev in vsak je vsakemu stisnil roko. "
            "Koliko stiskov rok je bilo?",
            f"{n} friends met and each shook hands with everyone else. "
            "How many handshakes were there?",
        ),
        required_numbers=_numbers(n),
    )


def _comb_row(rng: random.Random, top: int, lang: Language) -> TemplateDraft:
    """
    Count the ways to line up friends.

    :param rng: randomness.
    :param top: size bound.
    :param lang: skeleton language.
    :return: the draft.
    """
    n = rng.randint(3, min(top, 6))
    return TemplateDraft(
        kind="combinatorics",
        params={"variant": "row", "n": n},
        answer={"value": math.factorial(n)},
        solution_steps=[f"{n}! = {math.factorial(n)}"],
        question_skeleton=_t(
            lang,
            f"Сколькими способами можно выстроить в ряд {n} детей?",
            f"Na koliko načinov lahko postavimo {n} otrok v vrsto?",
            f"In how many ways can {n} children line up in a row?",
        ),
        required_numbers=_numbers(n),
    )


def _comb_podium(rng: random.Random, top: int, lang: Language) -> TemplateDraft:
    """
    Count the ways to award places among runners.

    :param rng: randomness.
    :param top: size bound.
    :param lang: skeleton language.
    :return: the draft.
    """
    n = rng.randint(4, max(4, top + 1))
    k = rng.randint(2, 3)
    return TemplateDraft(
        kind="combinatorics",
        params={"variant": "podium", "n": n, "k": k},
        answer={"value": math.perm(n, k)},
        solution_steps=[f"P({n}, {k}) = {math.perm(n, k)}"],
        question_skeleton=_t(
            lang,
            f"В забеге участвуют {n} бегунов. Сколькими способами можно "
            f"распределить первые {k} места?",
            f"V teku je {n} tekačev. Na koliko načinov lahko razdelimo prvih {k} mest?",
            f"{n} runners take part in a race. In how many ways can the "
            f"first {k} places be given out?",
        ),
        required_numbers=_numbers(n, k),
    )


def _comb_committee(rng: random.Random, top: int, lang: Language) -> TemplateDraft:
    """
    Count the ways to choose a group.

    :param rng: randomness.
    :param top: size bound.
    :param lang: skeleton language.
    :return: the draft.
    """
    n = rng.randint(5, max(5, top + 2))
    k = rng.randint(2, 3)
    return TemplateDraft(
        kind="combinatorics",
        params={"variant": "committee", "n": n, "k": k},
        answer={"value": math.comb(n, k)},
        solution_steps=[f"C({n}, {k}) = {math.comb(n, k)}"],
        question_skeleton=_t(
            lang,
            f"Из {n} учеников нужно выбрать {k} дежурных. "
            "Сколькими способами это можно сделать?",
            f"Izmed {n} učencev je treba izbrati {k} dežurne. "
            "Na koliko načinov je to mogoče?",
            f"{k} monitors must be chosen from {n} pupils. "
            "In how many ways can this be done?",
        ),
        required_numbers=_numbers(n, k),
    )


def _comb_adjacent(rng: random.Random, top: int, lang: Language) -> TemplateDraft:
    """
    Count line-ups where two named friends stand side by side.

    :param rng: randomness.
    :param top: size bound.
    :param lang: skeleton language.
    :return: the draft.
    """
    n = rng.randint(3, min(top, 6))
    count = 2 * math.factorial(n - 1)
    return TemplateDraft(
        kind="combinatorics",
        params={"variant": "adjacent", "n": n},
        answer={"value": count},
        solution_steps=[f"2 × {n - 1}! = {count}"],
        question_skeleton=_t(
            lang,
            f"{n} детей, среди которых Аня и Боря, встают в ряд. Сколькими "
            "способами они могут встать так, чтобы Аня и Боря стояли рядом?",
            f"{n} otrok, med njimi Ana in Boris, se postavi v vrsto. Na koliko "
            "načinov se lahko postavijo, da Ana in Boris stojita skupaj?",
            f"{n} children, including Ann and Bob, line up in a row. In how "
            "many ways can they stand so that Ann and Bob are neighbours?",
        ),
        required_numbers=_numbers(n),
    )


def _geometry(rng: random.Random, spec: _Spec) -> TemplateDraft:
    """
    Build a grid-figure problem: area, perimeter or counting squares.

    :param rng: randomness.
    :param spec: grade, level, track, language and forced variant.
    :return: the draft.
    """
    _, level, track, lang, variant = spec.unpack()
    chosen = _pick(rng, variant, ["cut_rect", "staircase", "squares"])
    size = 3 + level // 2 + (2 if track == Track.OLYMPIAD else 0)
    if chosen == "cut_rect":
        return _geo_cut_rect(rng, size, lang)
    if chosen == "staircase":
        return _geo_staircase(rng, size, lang)
    return _geo_squares(rng, max(2, size - 2), lang)


def _geo_cut_rect(rng: random.Random, size: int, lang: Language) -> TemplateDraft:
    """
    Area or perimeter of a rectangle with a corner cut out.

    :param rng: randomness.
    :param size: bound of the sides.
    :param lang: skeleton language.
    :return: the draft.
    """
    w, h = rng.randint(3, size + 1), rng.randint(3, size + 1)
    cw, ch = rng.randint(1, w - 1), rng.randint(1, h - 1)
    grid = [[0 if (r < ch and c >= w - cw) else 1 for c in range(w)] for r in range(h)]
    ask_area = rng.random() < 0.5
    value = w * h - cw * ch if ask_area else 2 * (w + h)
    steps = (
        [f"{w} × {h} − {cw} × {ch} = {value}"]
        if ask_area
        else [f"2 × ({w} + {h}) = {value}"]
    )
    what = _t(
        lang,
        "площадь" if ask_area else "периметр",
        "ploščino" if ask_area else "obseg",
        "area" if ask_area else "perimeter",
    )
    return TemplateDraft(
        kind="geometry",
        params={
            "variant": "cut_rect",
            "w": w,
            "h": h,
            "cw": cw,
            "ch": ch,
            "ask": "area" if ask_area else "perimeter",
        },
        answer={"value": str(value), "unit": "cm2" if ask_area else "cm"},
        solution_steps=steps,
        question_skeleton=_t(
            lang,
            f"Из прямоугольника {w} см на {h} см вырезали в углу прямоугольник "
            f"{cw} см на {ch} см. Найдите {what} получившейся фигуры.",
            f"Iz pravokotnika {w} cm krat {h} cm so v kotu izrezali pravokotnik "
            f"{cw} cm krat {ch} cm. Izračunaj {what} nastalega lika.",
            f"A rectangle {cw} cm by {ch} cm is cut out of the corner of a "
            f"{w} cm by {h} cm rectangle. Find the {what} of the figure.",
        ),
        body={"figure": {"shape": "rectilinear", "grid": grid, "unit": "cm"}},
        required_numbers=_numbers(w, h, cw, ch),
    )


def _geo_staircase(rng: random.Random, size: int, lang: Language) -> TemplateDraft:
    """
    Area or perimeter of a staircase of unit-wide columns.

    :param rng: randomness.
    :param size: bound of the heights.
    :param lang: skeleton language.
    :return: the draft.
    """
    count = rng.randint(3, min(size, 6))
    heights = sorted((rng.randint(1, size) for _ in range(count)), reverse=True)
    top = heights[0]
    grid = [
        [1 if heights[c] > top - 1 - r else 0 for c in range(count)] for r in range(top)
    ]
    ask_area = rng.random() < 0.5
    value = sum(heights) if ask_area else 2 * (top + count)
    what = _t(
        lang,
        "площадь" if ask_area else "периметр",
        "ploščino" if ask_area else "obseg",
        "area" if ask_area else "perimeter",
    )
    listed = ", ".join(str(x) for x in heights)
    return TemplateDraft(
        kind="geometry",
        params={
            "variant": "staircase",
            "heights": heights,
            "ask": "area" if ask_area else "perimeter",
        },
        answer={"value": str(value), "unit": "cm2" if ask_area else "cm"},
        solution_steps=[
            f"{' + '.join(str(x) for x in heights)} = {value}"
            if ask_area
            else f"2 × ({top} + {count}) = {value}"
        ],
        question_skeleton=_t(
            lang,
            f"Фигура-лесенка состоит из столбцов шириной 1 см и высотой "
            f"{listed} см. Найдите {what} фигуры.",
            f"Lik stopnice sestavljajo stolpci širine 1 cm in višin {listed} cm. "
            f"Izračunaj {what} lika.",
            f"A staircase figure is made of columns 1 cm wide and "
            f"{listed} cm tall. Find the {what} of the figure.",
        ),
        body={"figure": {"shape": "rectilinear", "grid": grid, "unit": "cm"}},
        required_numbers=_numbers(*heights),
    )


def _geo_squares(rng: random.Random, size: int, lang: Language) -> TemplateDraft:
    """
    Count all squares in a rectangular grid.

    :param rng: randomness.
    :param size: bound of the sides.
    :param lang: skeleton language.
    :return: the draft.
    """
    rows, cols = rng.randint(2, size), rng.randint(2, size)
    total = sum((rows - k + 1) * (cols - k + 1) for k in range(1, min(rows, cols) + 1))
    return TemplateDraft(
        kind="geometry",
        params={"variant": "squares", "rows": rows, "cols": cols},
        answer={"value": str(total), "unit": None},
        solution_steps=[f"{rows}×{cols}: {total}"],
        question_skeleton=_t(
            lang,
            f"Сколько всего квадратов можно найти на клетчатом поле "
            f"{rows} на {cols} клеток?",
            f"Koliko vseh kvadratov je na kvadratni mreži {rows} krat {cols} "
            "kvadratkov?",
            f"How many squares of any size are there on a {rows} by {cols} "
            "grid of cells?",
        ),
        body={"figure": {"shape": "grid", "rows": rows, "cols": cols}},
        required_numbers=_numbers(rows, cols),
    )


def _partition(rng: random.Random, spec: _Spec) -> TemplateDraft:
    """
    Build a cutting or number-sum partition task with an example solution.

    :param rng: randomness.
    :param spec: grade, level, track, language and forced variant.
    :return: the draft; the example always satisfies the constraints.
    """
    _, level, track, lang, variant = spec.unpack()
    chosen = _pick(rng, variant, ["cut", "sums"])
    big = level + (3 if track == Track.OLYMPIAD else 0)
    for _ in range(50):
        draft = (
            _partition_cut(rng, big, lang)
            if chosen == "cut"
            else _partition_sums(rng, big, lang)
        )
        body = draft.body
        example = draft.answer["assignment"]
        if check_assignment(body["cells"], body["parts"], body["constraints"], example):
            return draft
    return _partition_fallback(lang)


def _snake(cells: list[list[int]]) -> list[tuple[int, int]]:
    """
    List the present cells in boustrophedon order.

    :param cells: grid, 0 for holes.
    :return: coordinates; neighbours in the list are often adjacent.
    """
    order: list[tuple[int, int]] = []
    for r, row in enumerate(cells):
        columns = range(len(row)) if r % 2 == 0 else reversed(range(len(row)))
        order.extend((r, c) for c in columns if row[c])
    return order


def _chunked(cells: list[list[int]], parts: int) -> list[list[int]] | None:
    """
    Cut the snake order of a grid into equal consecutive chunks.

    :param cells: grid, 0 for holes.
    :param parts: number of chunks.
    :return: assignment with 1-based parts, or ``None`` if not divisible.
    """
    order = _snake(cells)
    if not order or len(order) % parts:
        return None
    size = len(order) // parts
    assignment = [[0] * len(row) for row in cells]
    for index, (r, c) in enumerate(order):
        assignment[r][c] = index // size + 1
    return assignment


def _partition_cut(rng: random.Random, big: int, lang: Language) -> TemplateDraft:
    """
    Cut a figure into equal connected parts.

    :param rng: randomness.
    :param big: size knob.
    :param lang: skeleton language.
    :return: the draft; may be invalid and is checked by the caller.
    """
    rows, cols = rng.randint(2, 3 + big // 3), rng.randint(3, 4 + big // 2)
    cells = [[1] * cols for _ in range(rows)]
    if big >= 5 and rows > 2 and cols > 3:
        cells[0][cols - 1] = 0
        cells[rows - 1][0] = 0
    total = sum(map(sum, cells))
    parts_options = [k for k in range(2, min(6, total // 2) + 1) if total % k == 0]
    parts = rng.choice(parts_options or [2])
    assignment = _chunked(cells, parts) or [[0]]
    return TemplateDraft(
        kind="partition",
        params={"variant": "cut", "rows": rows, "cols": cols, "parts": parts},
        answer={"assignment": assignment},
        solution_steps=[format_assignment(assignment)],
        question_skeleton=_t(
            lang,
            f"Разрежьте фигуру по линиям сетки на {parts} равные по площади "
            "связные части.",
            f"Lik po črtah mreže razreži na {parts} povezane dele enake ploščine.",
            f"Cut the figure along the grid lines into {parts} connected "
            "parts of equal area.",
        ),
        body={
            "cells": cells,
            "parts": parts,
            "constraints": [{"type": "equal_area"}, {"type": "connected"}],
        },
    )


def _partition_sums(rng: random.Random, big: int, lang: Language) -> TemplateDraft:
    """
    Cut a board of numbers into connected parts with equal sums.

    :param rng: randomness.
    :param big: size knob.
    :param lang: skeleton language.
    :return: the draft; may be invalid and is checked by the caller.
    """
    parts = rng.randint(2, 2 + big // 4)
    size = rng.randint(2, 4)
    pairs = [
        (r, (parts * size) // r)
        for r in range(2, parts * size)
        if (parts * size) % r == 0 and (parts * size) // r >= 2
    ]
    rows, cols = rng.choice(pairs or [(1, parts * size)])
    target = rng.randint(size, 9 * size)
    cells = [[0] * cols for _ in range(rows)]
    order = _snake([[1] * cols for _ in range(rows)])
    for p in range(parts):
        chunk = order[p * size : (p + 1) * size]
        values = [1] * size
        for _ in range(target - size):
            values[rng.choice([i for i, v in enumerate(values) if v < 9])] += 1
        for (r, c), v in zip(chunk, values, strict=True):
            cells[r][c] = v
    assignment = _chunked(cells, parts) or [[0]]
    return TemplateDraft(
        kind="partition",
        params={
            "variant": "sums",
            "rows": rows,
            "cols": cols,
            "parts": parts,
            "sum": target,
        },
        answer={"assignment": assignment},
        solution_steps=[format_assignment(assignment)],
        question_skeleton=_t(
            lang,
            f"Разрежьте таблицу на {parts} связные части так, чтобы сумма "
            f"чисел в каждой части равнялась {target}.",
            f"Tabelo razreži na {parts} povezane dele tako, da je vsota števil "
            f"v vsakem delu {target}.",
            f"Cut the table into {parts} connected parts so that the numbers "
            f"in every part add up to {target}.",
        ),
        body={
            "cells": cells,
            "parts": parts,
            "constraints": [
                {"type": "connected"},
                {"type": "sum_each", "value": target},
            ],
        },
    )


def _partition_fallback(lang: Language) -> TemplateDraft:
    """
    A fixed valid task used if sampling kept failing.

    :param lang: skeleton language.
    :return: 2 by 4 rectangle cut into two halves.
    """
    cells = [[1] * 4 for _ in range(2)]
    assignment = [[1, 1, 2, 2], [1, 1, 2, 2]]
    return TemplateDraft(
        kind="partition",
        params={"variant": "cut", "rows": 2, "cols": 4, "parts": 2},
        answer={"assignment": assignment},
        solution_steps=[format_assignment(assignment)],
        question_skeleton=_t(
            lang,
            "Разрежьте фигуру по линиям сетки на 2 равные по площади связные части.",
            "Lik po črtah mreže razreži na 2 povezana dela enake ploščine.",
            "Cut the figure along the grid lines into 2 connected parts of equal area.",
        ),
        body={
            "cells": cells,
            "parts": 2,
            "constraints": [{"type": "equal_area"}, {"type": "connected"}],
        },
    )


TEMPLATE_VARIANTS: dict[str, tuple[str, ...]] = {
    "numeric": ("chain", "chain_div", "missing", "between", "ordering"),
    "expression": ("default",),
    "combinatorics": (
        "outfits",
        "handshakes",
        "row",
        "podium",
        "committee",
        "adjacent",
    ),
    "partition": ("cut", "sums"),
    "geometry": ("cut_rect", "staircase", "squares"),
}

_BUILDERS: dict[str, Callable[[random.Random, _Spec], TemplateDraft]] = {
    "numeric": _numeric,
    "expression": _expression,
    "combinatorics": _combinatorics,
    "partition": _partition,
    "geometry": _geometry,
}

_COMBINATORICS: dict[str, Callable[[random.Random, int, Language], TemplateDraft]] = {
    "outfits": _comb_outfits,
    "handshakes": _comb_handshakes,
    "row": _comb_row,
    "podium": _comb_podium,
    "committee": _comb_committee,
    "adjacent": _comb_adjacent,
}
