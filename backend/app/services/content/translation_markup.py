"""Protect numbers and formulas from machine translation with XML tags."""
# ruff: noqa: RUF001

import re

PROTECT_TAG = "x"

_NUM = r"\d+(?:[.,]\d+)?%?"
_ATOM = rf"\(*(?:(?<!\w)[-−])?(?:{_NUM}|[A-Za-z](?![A-Za-z]))\)*"
_OP = r"[-+*/^=<>−–×÷·≤≥≠]"
_CHAIN = rf"{_ATOM}(?:\s*{_OP}\s*{_ATOM})+"
_PROTECTED_RE = re.compile(
    rf"\$\$.+?\$\$|\$[^$\n]+\$|(?<![A-Za-z]){_CHAIN}|(?:(?<!\w)[-−])?{_NUM}",
    re.DOTALL,
)
_OPEN = f"<{PROTECT_TAG}>"
_CLOSE = f"</{PROTECT_TAG}>"
_NUMERIC_ENTITY_RE = re.compile(r"&#(x[0-9a-fA-F]+|\d+);")
_TAG_RE = re.compile(rf"</?{PROTECT_TAG}>")


def _escape(text: str) -> str:
    """
    Escape the characters XML handling treats as markup.

    :param text: raw text.
    :return: escaped text.
    """
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def protect(text: str) -> str:
    """
    Wrap numbers, fractions, expressions and ``$...$`` formulas in tags.

    The rest of the text is XML-escaped so that the result is valid input
    for a translator working in XML tag handling mode.

    :param text: raw text.
    :return: text ready to be translated with ``ignore_tags=["x"]``.
    """
    parts: list[str] = []
    position = 0
    for match in _PROTECTED_RE.finditer(text):
        token = match.group().rstrip()
        end = match.start() + len(token)
        parts.append(_escape(text[position : match.start()]))
        parts.append(f"{_OPEN}{_escape(token)}{_CLOSE}")
        position = end
    parts.append(_escape(text[position:]))
    return "".join(parts)


def unprotect(text: str) -> str:
    """
    Strip the protection tags and undo the escaping.

    :param text: translated text.
    :return: plain text.
    """
    plain = _TAG_RE.sub("", text)
    plain = (
        plain.replace("&lt;", "<")
        .replace("&gt;", ">")
        .replace("&quot;", '"')
        .replace("&apos;", "'")
    )
    plain = _NUMERIC_ENTITY_RE.sub(lambda m: _decode_numeric(m.group(1)), plain)
    return plain.replace("&amp;", "&")


def _decode_numeric(code: str) -> str:
    """
    Decode the body of a numeric character reference.

    :param code: digits, or ``x`` followed by hex digits.
    :return: the character.
    """
    value = int(code[1:], 16) if code[0] == "x" else int(code)
    return chr(value)
