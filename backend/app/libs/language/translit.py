import re

import iuliia
from unidecode import unidecode

USERNAME_BASE_MAX = 140
_NOT_ALLOWED = re.compile(r"[^a-z0-9_]")


def slugify(text: str) -> str:
    """
    Transliterate text to a lowercase ``[a-z0-9_]`` slug.

    Cyrillic goes through ``iuliia`` (Wikipedia schema), anything else
    left, such as diacritics, through ``unidecode``; other characters drop.

    :param text: arbitrary text, e.g. a first name.
    :return: slug, possibly empty.
    """
    latin = unidecode(iuliia.translate(text, schema=iuliia.WIKIPEDIA))
    return _NOT_ALLOWED.sub("", latin.lower().replace(" ", "_"))


def slugify_username(first: str, last: str) -> str:
    """
    Build the default username ``<first>_<last>`` from a person's name.

    :param first: first name.
    :param last: last name.
    :return: username of ``[a-z0-9_]``, at most ``USERNAME_BASE_MAX`` long,
        leaving room for a numeric suffix; ``user`` if nothing is left.
    """
    parts = [part for part in (slugify(first), slugify(last)) if part]
    joined = "_".join(parts)[:USERNAME_BASE_MAX].rstrip("_")
    return joined or "user"
