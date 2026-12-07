from typing import Protocol


class PdfRenderer(Protocol):
    """Turns a PDF into page images."""

    async def render(self, pdf_bytes: bytes, dpi: int = 200) -> list[bytes]:
        """
        Render every page of a PDF.

        :param pdf_bytes: PDF file content.
        :param dpi: rendering resolution.
        :return: PNG image per page, in page order.
        """
