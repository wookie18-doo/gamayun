"""Pure helpers to compare math answers: numbers, sets, text, partitions."""
# ruff: noqa: RUF001, RUF002  # Cyrillic and unicode minus are intentional

import re
import unicodedata
from collections import deque
from collections.abc import Mapping, Sequence
from fractions import Fraction
from typing import Any, Literal

PARTITION_ANSWER_FORMAT = (
    "Rows of the grid separated by ' / ', cells by spaces; every cell holds "
    "the number of its part (1..N), a hole of the figure is written as 0. "
    "Example: '1 1 2 / 1 2 2'."
)

PartitionVerdict = Literal["valid", "invalid", "unparsable"]

_NUM_PART = re.compile(r"^(?P<num>-?[\d\s.,/]*\d)\s*(?P<rest>.*)$", re.DOTALL)
_REST = re.compile(r"^%?\s*(?:[^\W\d_]\S*(?:\s+[^\W\d_]\S*)*)?\s*[.,;!]*$")
_MIXED = re.compile(r"^(-?)(\d+) (\d+)/(\d+)$")
_FRACTION = re.compile(r"^(-?)(\d+)/(\d+)$")
_DECIMAL = re.compile(r"^(-?)(\d{1,3}(?: \d{3})+|\d+)(?:[.,](\d+))?$")
_HOLES = {"-", ".", "x", "X", "#"}


def normalize_number(s: str) -> Fraction | None:
    """
    Read a number written by a child.

    Accepts integers, decimals with ``.`` or ``,``, thousands separated by
    spaces, fractions ``3/4``, mixed numbers ``1 1/2``, the unicode minus,
    a percent sign (the value is kept as written: ``50%`` is 50) and a
    trailing unit or full stop.

    :param s: raw text.
    :return: exact value or ``None`` if the text is not a number.
    """
    text = re.sub(r"[\s   ]+", " ", s).strip()
    text = re.sub(r"[−–—]", "-", text).lstrip("=").strip()
    text = re.sub(r"^-\s+", "-", text)
    text = re.sub(r"\s*/\s*", "/", text)
    match = _NUM_PART.match(text)
    if match is None or _REST.match(match["rest"]) is None:
        return None
    return _parse_plain(match["num"])


def normalize_text(s: str) -> str:
    """
    Normalize a short text answer for comparison.

    :param s: raw text.
    :return: case-folded text without punctuation, with ``ё`` as ``е``.
    """
    text = unicodedata.normalize("NFKC", s).casefold().replace("ё", "е")
    text = "".join(
        " " if ch.isspace() else ch
        for ch in text
        if unicodedata.category(ch)[0] not in {"P", "S"}
    )
    return " ".join(text.split())


def normalize_set(s: str) -> frozenset[Fraction | str]:
    """
    Read an unordered collection of answers such as ``1; 2; 3``.

    Answers are separated by semicolons or line breaks only; a comma is part
    of an item, so ``3,5`` is a decimal.

    :param s: raw text.
    :return: items as numbers where possible, else normalized text.
    """
    return frozenset(normalize_item(part) for part in _split_items(s))


def normalize_item(s: str) -> Fraction | str:
    """
    Normalize one answer item.

    :param s: raw text.
    :return: a number if the text is one, else the normalized text.
    """
    number = normalize_number(s)
    return number if number is not None else normalize_text(s)


def logic_matches(answer: Mapping[str, Any], extracted: str) -> bool:
    """
    Compare a free-form answer with the stored one.

    :param answer: stored ``LogicAnswer`` data (``text`` or ``items``).
    :param extracted: answer read from the submission.
    :return: whether they agree as a set, a number or a text.
    """
    items = answer.get("items")
    if items is not None:
        return normalize_set(extracted) == frozenset(
            normalize_item(str(item)) for item in items
        )
    text = str(answer["text"])
    want = normalize_number(text)
    got = normalize_number(extracted)
    if want is not None and got is not None:
        return want == got
    return normalize_text(text) == normalize_text(extracted)


def format_assignment(assignment: Sequence[Sequence[int]]) -> str:
    """
    Write a cell-to-part assignment in the canonical text form.

    :param assignment: rows of part numbers, 0 for holes.
    :return: e.g. ``"1 1 2 / 1 2 2"``.
    """
    return " / ".join(" ".join(str(c) for c in row) for row in assignment)


def parse_assignment(text: str) -> list[list[int]] | None:
    """
    Parse the canonical text form of an assignment.

    :param text: rows split by ``/``, ``|`` or newlines, cells by spaces; a
        row without spaces such as ``"112"`` is read digit by digit.
    :return: rows of part numbers (holes as 0) or ``None`` if unparsable.
    """
    rows: list[list[int]] = []
    for raw in re.split(r"[/|\n]+", text):
        tokens = raw.replace(",", " ").split()
        if not tokens:
            continue
        if len(tokens) == 1 and len(tokens[0]) > 1:
            tokens = list(tokens[0])
        row: list[int] = []
        for token in tokens:
            if token in _HOLES:
                row.append(0)
            elif token.isascii() and token.isdigit():
                row.append(int(token))
            else:
                return None
        rows.append(row)
    return rows or None


def validate_partition(
    body: Mapping[str, Any], extracted_answer_text: str
) -> PartitionVerdict:
    """
    Check a child's partition against the constraints of the task.

    Any assignment satisfying all constraints is valid, not only the stored
    example.

    :param body: ``PartitionBody`` data: ``cells``, ``parts``, ``constraints``.
    :param extracted_answer_text: assignment in the canonical text form.
    :return: ``valid``, ``invalid`` or ``unparsable`` (bad text, wrong shape
        or an unknown constraint).
    """
    assignment = parse_assignment(extracted_answer_text)
    cells: list[list[int]] = body["cells"]
    if assignment is None or [len(r) for r in assignment] != [len(r) for r in cells]:
        return "unparsable"
    try:
        ok = check_assignment(
            cells, int(body["parts"]), body["constraints"], assignment
        )
    except ValueError:
        return "unparsable"
    return "valid" if ok else "invalid"


def check_assignment(
    cells: Sequence[Sequence[int]],
    parts: int,
    constraints: Sequence[Mapping[str, Any]],
    assignment: Sequence[Sequence[int]],
) -> bool:
    """
    Check an assignment of the same shape as the grid.

    :param cells: grid, 0 marks a hole, other values are cell numbers.
    :param parts: number of parts.
    :param constraints: ``equal_area``, ``connected`` and ``sum_each`` items.
    :param assignment: part number of every cell, 0 for holes.
    :raises ValueError: on an unknown or malformed constraint.
    :return: whether every constraint holds.
    """
    groups: dict[int, list[tuple[int, int]]] = {p: [] for p in range(1, parts + 1)}
    for r, row in enumerate(cells):
        for c, value in enumerate(row):
            label = assignment[r][c]
            if (value == 0) != (label == 0):
                return False
            if label:
                if label not in groups:
                    return False
                groups[label].append((r, c))
    if any(not group for group in groups.values()):
        return False
    return all(_holds(c, cells, groups) for c in constraints)


def _split_items(s: str) -> list[str]:
    """
    Split text into answer items.

    Only a semicolon or a line break separates items; a comma never does, so
    ``3,5`` stays a decimal. Shift+Enter in a messenger makes a line break.

    :param s: raw text.
    :return: non-empty stripped parts.
    """
    parts = re.split(r"[;\n\r\u2028\u2029]+", s)
    return [part.strip() for part in parts if part.strip()]


def _parse_plain(num: str) -> Fraction | None:
    """
    Parse a cleaned number: integer, decimal, fraction or mixed number.

    :param num: text matched by one of the number forms.
    :return: value or ``None``.
    """
    if m := _MIXED.match(num):
        if int(m[4]) == 0:
            return None
        value = int(m[2]) + Fraction(int(m[3]), int(m[4]))
        return -value if m[1] else value
    if m := _FRACTION.match(num):
        if int(m[3]) == 0:
            return None
        value = Fraction(int(m[2]), int(m[3]))
        return -value if m[1] else value
    if m := _DECIMAL.match(num):
        digits = m[3] or ""
        value = Fraction(int(m[2].replace(" ", "") + digits), 10 ** len(digits))
        return -value if m[1] else value
    return None


def _holds(
    constraint: Mapping[str, Any],
    cells: Sequence[Sequence[int]],
    groups: Mapping[int, list[tuple[int, int]]],
) -> bool:
    """
    Evaluate one constraint.

    :param constraint: constraint with a ``type``.
    :param cells: grid of cell numbers.
    :param groups: coordinates of the cells of every part.
    :raises ValueError: on an unknown or malformed constraint.
    :return: whether it holds.
    """
    kind = constraint.get("type")
    if kind == "equal_area":
        return len({len(group) for group in groups.values()}) == 1
    if kind == "connected":
        return all(_is_connected(group) for group in groups.values())
    if kind == "sum_each":
        target = constraint.get("value")
        if not isinstance(target, int):
            raise ValueError("sum_each needs an integer value")
        return all(sum(cells[r][c] for r, c in g) == target for g in groups.values())
    raise ValueError(f"unknown constraint: {kind!r}")


def _is_connected(group: Sequence[tuple[int, int]]) -> bool:
    """
    Tell whether cells form one edge-connected region.

    :param group: cell coordinates.
    :return: connectivity.
    """
    cells = set(group)
    start = next(iter(cells))
    seen = {start}
    queue = deque([start])
    while queue:
        r, c = queue.popleft()
        for nxt in ((r + 1, c), (r - 1, c), (r, c + 1), (r, c - 1)):
            if nxt in cells and nxt not in seen:
                seen.add(nxt)
                queue.append(nxt)
    return len(seen) == len(cells)
