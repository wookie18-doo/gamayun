from typing import Protocol


class SampleRenderer(Protocol):
    """Draws a handwriting sample on ruled lines."""

    def render(self, text: str, *, lines: int, language: str) -> bytes:
        """
        Draw a sample.

        :param text: letter, joining or word to show.
        :param lines: number of ruled rows to draw, the first holds the sample.
        :param language: language code; picks the line style and the font.
        :return: PNG bytes.
        """
        ...
