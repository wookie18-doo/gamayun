import asyncio
import io
import threading

import pypdfium2 as pdfium

from app.libs.documents.errors import PdfRenderError

_PDF_POINTS_PER_INCH = 72


class PdfiumRenderer:
    """PdfRenderer backed by pypdfium2."""

    async def render(self, pdf_bytes: bytes, dpi: int = 200) -> list[bytes]:
        """
        Render every page of a PDF in a worker thread.

        :param pdf_bytes: PDF file content.
        :param dpi: rendering resolution.
        :raises PdfRenderError: if the PDF is invalid or rendering fails.
        :return: PNG image per page, in page order.
        """
        return await asyncio.to_thread(_render_sync, pdf_bytes, dpi)


def _render_sync(pdf_bytes: bytes, dpi: int) -> list[bytes]:
    """
    Render all pages synchronously.

    :param pdf_bytes: PDF file content.
    :param dpi: rendering resolution.
    :raises PdfRenderError: if the PDF is invalid or rendering fails.
    :return: PNG image per page.
    """
    with _PDFIUM_LOCK:
        return _render_locked(pdf_bytes, dpi)


def _render_locked(pdf_bytes: bytes, dpi: int) -> list[bytes]:
    """
    Render all pages; the caller must hold the PDFium lock.

    :param pdf_bytes: PDF file content.
    :param dpi: rendering resolution.
    :raises PdfRenderError: if the PDF is invalid or rendering fails.
    :return: PNG image per page.
    """
    try:
        pdf = pdfium.PdfDocument(pdf_bytes)
    except pdfium.PdfiumError as exc:
        raise PdfRenderError("cannot open PDF") from exc
    try:
        pages: list[bytes] = []
        for index in range(len(pdf)):
            page = pdf[index]
            try:
                bitmap = page.render(scale=dpi / _PDF_POINTS_PER_INCH)
                buffer = io.BytesIO()
                bitmap.to_pil().save(buffer, format="PNG")
            finally:
                page.close()
            pages.append(buffer.getvalue())
    except pdfium.PdfiumError as exc:
        raise PdfRenderError("cannot render PDF page") from exc
    finally:
        pdf.close()
    return pages


# PDFium is not thread-safe; one lock serializes all renders across loops
_PDFIUM_LOCK = threading.Lock()
