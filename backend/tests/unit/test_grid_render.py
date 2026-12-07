import io

import pytest
from PIL import Image

from app.libs.imaging.grid import CELL_PX, MARGIN_PX, render_grid

_WHITE = (255, 255, 255)


def _open(data: bytes) -> Image.Image:
    return Image.open(io.BytesIO(data)).convert("RGB")


def _center(row: int, col: int) -> tuple[int, int]:
    return MARGIN_PX + col * CELL_PX + CELL_PX // 2, MARGIN_PX + row * CELL_PX + 3


def test_the_picture_is_a_png_sized_by_the_grid() -> None:
    """Two rows by five columns plus a margin around."""
    data = render_grid([[1] * 5, [1] * 5])

    image = _open(data)

    assert data.startswith(b"\x89PNG")
    assert image.size == (5 * CELL_PX + 2 * MARGIN_PX, 2 * CELL_PX + 2 * MARGIN_PX)


def test_cells_are_drawn_and_holes_are_left_empty() -> None:
    """A hole of the figure stays white; a present cell is filled."""
    image = _open(render_grid([[1, 0], [1, 1]]))

    assert image.getpixel(_center(0, 0)) != _WHITE
    assert image.getpixel(_center(0, 1)) == _WHITE
    assert image.getpixel(_center(1, 1)) != _WHITE


def test_numbers_are_drawn_only_when_asked() -> None:
    """The sums variant needs the values; a plain shape does not."""
    cells = [[7, 3], [5, 9]]

    plain = render_grid(cells)
    numbered = render_grid(cells, numbers=True)

    assert plain != numbered


@pytest.mark.parametrize("cells", [[], [[]], [[1, 1], [1]]])
def test_a_missing_or_ragged_grid_is_refused(cells: list[list[int]]) -> None:
    """Only a non-empty rectangular grid can be drawn."""
    with pytest.raises(ValueError, match="grid"):
        render_grid(cells)


def test_a_grid_without_any_cell_is_refused() -> None:
    """A picture of nothing is useless."""
    with pytest.raises(ValueError, match="grid"):
        render_grid([[0, 0], [0, 0]])
