import uuid
from collections.abc import Sequence
from dataclasses import dataclass

from app.libs.imaging.grid import render_grid
from app.libs.imaging.protocol import SampleRenderer
from app.libs.storage.protocol import Storage
from app.services.errors import ValidationError
from app.services.subjects.base import GRID_KIND, MediaSpec
from app.services.subjects.copybook import LINES_MAX, SAMPLE_KIND

PNG = "image/png"


@dataclass(frozen=True)
class StoredMedia:
    """A picture drawn for an exercise and put into storage."""

    position: int
    storage_key: str
    mime: str


class MediaMaker:
    """Draws the pictures a generated exercise asks for and stores them."""

    def __init__(self, storage: Storage, renderer: SampleRenderer) -> None:
        self.storage = storage
        self.renderer = renderer

    async def make(
        self,
        family_id: uuid.UUID,
        exercise_id: uuid.UUID,
        specs: Sequence[MediaSpec],
    ) -> list[StoredMedia]:
        """
        Draw and store the pictures of an exercise.

        :param family_id: owner family, part of the storage key.
        :param exercise_id: the exercise the pictures belong to.
        :param specs: pictures to draw.
        :raises ValidationError: for an unknown picture kind or bad spec.
        :return: the stored pictures in order; the caller adds the media rows.
        """
        stored: list[StoredMedia] = []
        for position, spec in enumerate(specs):
            if spec.kind == SAMPLE_KIND:
                data = self._sample(spec)
            elif spec.kind == GRID_KIND:
                data = self._grid(spec)
            else:
                raise ValidationError(f"unknown media kind {spec.kind!r}")
            key = f"exercises/{family_id}/{exercise_id}/{position}.png"
            await self.storage.put(key, data, PNG)
            stored.append(StoredMedia(position=position, storage_key=key, mime=PNG))
        return stored

    def _sample(self, spec: MediaSpec) -> bytes:
        text = str(spec.spec.get("text", "")).strip()
        lines = int(spec.spec.get("lines", 2))
        if not text or not 1 <= lines <= LINES_MAX:
            raise ValidationError("bad copybook sample spec")
        return self.renderer.render(
            text, lines=lines, language=str(spec.spec.get("language", "ru"))
        )

    @staticmethod
    def _grid(spec: MediaSpec) -> bytes:
        cells = spec.spec.get("cells")
        if not isinstance(cells, list):
            raise ValidationError("bad grid spec")
        try:
            return render_grid(cells, numbers=bool(spec.spec.get("numbers", False)))
        except (ValueError, TypeError) as exc:
            raise ValidationError("bad grid spec") from exc

