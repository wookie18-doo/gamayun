"""Draws the grid figure of a partition task as a picture."""

import io
from collections.abc import Sequence

from PIL import Image, ImageDraw, ImageFont

CELL_PX = 64
MARGIN_PX = 16
_FONT_PX = 30
_BACKGROUND = (255, 255, 255)
_FILL = (222, 234, 252)
_LINE = (40, 40, 40)
_TEXT = (20, 20, 20)
_LINE_PX = 2


def render_grid(cells: Sequence[Sequence[int]], *, numbers: bool = False) -> bytes:
    """
    Draw a grid so a child can see the figure to cut.

    :param cells: rows of the grid; ``0`` is a hole of the figure.
    :param numbers: write the value of every cell, for tasks that add them up.
    :raises ValueError: if the grid is empty, ragged or has no cell to draw.
    :return: PNG bytes.
    """
    if not cells or not cells[0] or any(len(row) != len(cells[0]) for row in cells):
        raise ValueError("grid must be a non-empty rectangular grid")
    if not any(value for row in cells for value in row):
        raise ValueError("grid has no cells to draw")
    width = len(cells[0]) * CELL_PX + 2 * MARGIN_PX
    height = len(cells) * CELL_PX + 2 * MARGIN_PX
    image = Image.new("RGB", (width, height), _BACKGROUND)
    draw = ImageDraw.Draw(image)
    font = ImageFont.load_default(size=_FONT_PX)
    for r, row in enumerate(cells):
        for c, value in enumerate(row):
            if not value:
                continue
            left, top = MARGIN_PX + c * CELL_PX, MARGIN_PX + r * CELL_PX
            draw.rectangle(
                (left, top, left + CELL_PX, top + CELL_PX),
                fill=_FILL,
                outline=_LINE,
                width=_LINE_PX,
            )
            if numbers:
                _write_centered(draw, str(value), font, (left, top))
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def _write_centered(
    draw: ImageDraw.ImageDraw,
    text: str,
    font: ImageFont.FreeTypeFont | ImageFont.ImageFont,
    corner: tuple[int, int],
) -> None:
    box = draw.textbbox((0, 0), text, font=font)
    x = corner[0] + (CELL_PX - (box[2] - box[0])) // 2 - box[0]
    y = corner[1] + (CELL_PX - (box[3] - box[1])) // 2 - box[1]
    draw.text((x, y), text, fill=_TEXT, font=font)
