import uuid

import pytest

from app.services.errors import ValidationError
from app.services.subjects.base import GRID_KIND, MediaSpec
from app.services.subjects.media import MediaMaker
from tests.fakes import FakeStorage

FAMILY = uuid.uuid4()


class _NoRenderer:
    def render(self, text: str, *, lines: int, language: str) -> bytes:
        raise AssertionError("the copybook renderer must not be used for grids")


async def test_a_grid_spec_is_drawn_and_stored_under_the_exercise_key() -> None:
    """The figure of a partition task becomes a stored PNG picture."""
    storage = FakeStorage()
    exercise_id = uuid.uuid4()
    spec = MediaSpec(kind=GRID_KIND, spec={"cells": [[1, 1, 0], [1, 1, 1]]})

    stored = await MediaMaker(storage, _NoRenderer()).make(  # type: ignore[arg-type]
        FAMILY, exercise_id, [spec]
    )

    key = f"exercises/{FAMILY}/{exercise_id}/0.png"
    assert [(item.position, item.mime, item.storage_key) for item in stored] == [
        (0, "image/png", key)
    ]
    assert (await storage.get(key)).startswith(b"\x89PNG")
    assert storage.content_types[key] == "image/png"


@pytest.mark.parametrize(
    "spec",
    [
        MediaSpec(kind=GRID_KIND, spec={}),
        MediaSpec(kind=GRID_KIND, spec={"cells": []}),
        MediaSpec(kind=GRID_KIND, spec={"cells": [[1, 1], [1]]}),
        MediaSpec(kind=GRID_KIND, spec={"cells": [[0, 0]]}),
        MediaSpec(kind=GRID_KIND, spec={"cells": "11/11"}),
    ],
)
async def test_a_bad_grid_spec_is_a_validation_error(spec: MediaSpec) -> None:
    """Nonsense specs are refused instead of storing a broken picture."""
    with pytest.raises(ValidationError):
        await MediaMaker(FakeStorage(), _NoRenderer()).make(  # type: ignore[arg-type]
            FAMILY, uuid.uuid4(), [spec]
        )
