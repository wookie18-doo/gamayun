import asyncio
import io

import pytest
from PIL import Image

from app.libs.documents.errors import PdfRenderError
from app.libs.documents.pdf import PdfiumRenderer

PNG_MAGIC = b"\x89PNG\r\n\x1a\n"


def make_pdf(pages: int) -> bytes:
    """Build a PDF with white pages of 100x50 points."""
    images = [Image.new("RGB", (100, 50), "white") for _ in range(pages)]
    buffer = io.BytesIO()
    images[0].save(buffer, format="PDF", save_all=True, append_images=images[1:])
    return buffer.getvalue()


async def test_renders_png_page_per_pdf_page() -> None:
    """Renders png page per pdf page."""
    pages = await PdfiumRenderer().render(make_pdf(3), dpi=72)

    assert len(pages) == 3
    assert all(page.startswith(PNG_MAGIC) for page in pages)


async def test_dpi_scales_image_size() -> None:
    """Dpi scales image size."""
    renderer = PdfiumRenderer()
    pdf = make_pdf(1)

    low = Image.open(io.BytesIO((await renderer.render(pdf, dpi=72))[0]))
    high = Image.open(io.BytesIO((await renderer.render(pdf, dpi=144))[0]))

    assert abs(high.width - 2 * low.width) <= 2
    assert abs(high.height - 2 * low.height) <= 2


async def test_invalid_pdf_raises() -> None:
    """Invalid pdf raises."""
    with pytest.raises(PdfRenderError):
        await PdfiumRenderer().render(b"not a pdf")


async def test_concurrent_renders_succeed() -> None:
    """Concurrent renders succeed."""
    renderer = PdfiumRenderer()
    pdf = make_pdf(2)

    results = await asyncio.gather(*(renderer.render(pdf, dpi=72) for _ in range(4)))

    assert all(len(pages) == 2 for pages in results)
