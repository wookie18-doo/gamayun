from datetime import date

import pytest

from app.services.planning.tick_service import next_monday


@pytest.mark.parametrize(
    ("today", "expected"),
    [
        (date(2026, 11, 23), date(2026, 11, 30)),
        (date(2026, 11, 25), date(2026, 11, 30)),
        (date(2026, 11, 29), date(2026, 11, 30)),
        (date(2026, 12, 31), date(2027, 1, 4)),
    ],
)
def test_next_monday_is_always_ahead(today: date, expected: date) -> None:
    """A Monday gets the following Monday, never itself."""
    assert next_monday(today) == expected
