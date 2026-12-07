import io

import pytest
from PIL import Image

from app.libs.imaging.copybook import MAX_LINES, MARGIN, ROW_HEIGHT, WIDTH, PillowSampleRenderer
from app.libs.imaging.photos import compress_photo


def _size(data: bytes) -> tuple[int, int]:
    with Image.open(io.BytesIO(data)) as image:
        assert image.format == "PNG"
        return image.size


def test_sample_has_the_requested_rows() -> None:
    """The picture is as tall as its ruled rows and always 1000 px wide."""
    renderer = PillowSampleRenderer()
    assert _size(renderer.render("Аа", lines=3, language="ru")) == (
        WIDTH,
        3 * ROW_HEIGHT + MARGIN,
    )
    assert _size(renderer.render("Aa", lines=1, language="sl"))[1] == ROW_HEIGHT + MARGIN


@pytest.mark.parametrize(("lines", "rows"), [(0, 1), (99, MAX_LINES)])
def test_sample_rows_are_clamped(lines: int, rows: int) -> None:
    """Too few or too many rows are clamped to the allowed range."""
    data = PillowSampleRenderer().render("ма", lines=lines, language="ru")
    assert _size(data)[1] == rows * ROW_HEIGHT + MARGIN


def test_sample_draws_ink_on_the_first_row() -> None:
    """The sample is not blank: some pixel of the first row is dark."""
    data = PillowSampleRenderer().render("Oo", lines=2, language="en")
    with Image.open(io.BytesIO(data)) as image:
        darkest = min(
            min(image.getpixel((x, y)))
            for x in range(0, WIDTH, 4)
            for y in range(0, ROW_HEIGHT)
        )
    assert darkest < 120


def test_compress_photo_shrinks_and_returns_jpeg() -> None:
    """A large PNG becomes a JPEG whose longer side fits the limit."""
    buffer = io.BytesIO()
    Image.new("RGBA", (3000, 1500), (200, 10, 10, 255)).save(buffer, format="PNG")
    out = compress_photo(buffer.getvalue(), max_side=1000)
    with Image.open(io.BytesIO(out)) as image:
        assert image.format == "JPEG"
        assert image.mode == "RGB"
        assert max(image.size) == 1000
        assert image.size == (1000, 500)


def test_compress_photo_rejects_garbage() -> None:
    """Bytes that are not an image raise instead of passing through."""
    with pytest.raises(Exception):  # noqa: B017, PT011
        compress_photo(b"not an image")
