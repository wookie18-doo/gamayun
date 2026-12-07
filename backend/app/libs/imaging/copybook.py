import io
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

WIDTH = 1000
ROW_HEIGHT = 170
MARGIN = 40
GUIDE = (150, 180, 220)
SLANT = (205, 220, 240)
INK = (40, 40, 60)
TRACE = (190, 190, 205)
SLANT_STEP = 90
SLANT_SHIFT = 60
MAX_LINES = 8
_FALLBACK_FONTS = (
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/TTF/DejaVuSans.ttf",
)


class PillowSampleRenderer:
    """Copybook samples drawn with Pillow in a handwriting font."""

    def __init__(self, font_path: str = "") -> None:
        self._font_path = font_path

    def render(self, text: str, *, lines: int, language: str) -> bytes:
        """
        Draw a sample on ruled lines.

        The first row holds the sample in ink, the second a faint trace to
        copy over, the rest stay empty. Rows have four guide lines and slanted
        strokes.

        :param text: letter, joining or word to show.
        :param lines: number of rows, from 1 to 8.
        :param language: language code; reserved for per-language ruling.
        :return: PNG bytes.
        """
        rows = max(1, min(lines, MAX_LINES))
        image = Image.new("RGB", (WIDTH, rows * ROW_HEIGHT + MARGIN), "white")
        draw = ImageDraw.Draw(image)
        font = self._font(ROW_HEIGHT // 2 + 20)
        for row in range(rows):
            top = MARGIN // 2 + row * ROW_HEIGHT
            self._ruling(draw, top)
            if row < 2:  # noqa: PLR2004
                colour = INK if row == 0 else TRACE
                draw.text(
                    (MARGIN, top + ROW_HEIGHT // 2),
                    text,
                    font=font,
                    fill=colour,
                    anchor="ls",
                )
        buffer = io.BytesIO()
        image.save(buffer, format="PNG")
        return buffer.getvalue()

    @staticmethod
    def _ruling(draw: ImageDraw.ImageDraw, top: int) -> None:
        step = ROW_HEIGHT // 4
        for index in range(4):
            y = top + index * step
            draw.line([(MARGIN // 2, y), (WIDTH - MARGIN // 2, y)], fill=GUIDE, width=2)
        for x in range(MARGIN, WIDTH - MARGIN, SLANT_STEP):
            draw.line(
                [(x, top + 3 * step), (x + SLANT_SHIFT, top)], fill=SLANT, width=1
            )

    def _font(self, size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
        candidates = [self._font_path] if self._font_path else []
        candidates.extend(_FALLBACK_FONTS)
        for path in candidates:
            if path and Path(path).is_file():
                return ImageFont.truetype(path, size)
        return ImageFont.load_default(size)
