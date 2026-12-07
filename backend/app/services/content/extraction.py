from typing import Any

from pydantic import BaseModel, Field, field_validator, model_validator

from app.db.sql.models.enums import Grade, Language, PageKind, Track


class FigureBox(BaseModel):
    """Bounding box of a figure on the page, normalized to 0-1."""

    x0: float
    y0: float
    x1: float
    y1: float

    @field_validator("x0", "y0", "x1", "y1")
    @classmethod
    def _clamp(cls, value: float) -> float:
        """
        Clamp a coordinate into the page.

        :param value: raw coordinate.
        :return: value limited to 0..1.
        """
        return min(1.0, max(0.0, value))

    @model_validator(mode="after")
    def _order(self) -> FigureBox:
        """
        Swap reversed corners.

        :return: the box with ``x0 <= x1`` and ``y0 <= y1``.
        """
        self.x0, self.x1 = sorted((self.x0, self.x1))
        self.y0, self.y1 = sorted((self.y0, self.y1))
        return self


class ExtractedExercise(BaseModel):
    """One task found on a page."""

    number_in_book: str | None = None
    text: str = Field(min_length=1)
    figure: FigureBox | None = None
    task_type_code: str
    topic_code: str | None = None
    level: int = Field(default=1, ge=1, le=10)
    grade: Grade | None = None
    track: Track | None = None
    language: Language | None = None

    @field_validator("level", mode="before")
    @classmethod
    def _clamp_level(cls, value: Any) -> int:
        """
        Bring the model's difficulty into 1..10; garbage becomes 1.

        :param value: raw level.
        :return: level limited to 1..10.
        """
        try:
            return min(10, max(1, int(value)))
        except TypeError, ValueError:
            return 1

    @field_validator("figure", mode="wrap")
    @classmethod
    def _drop_bad_figure(cls, value: Any, handler: Any) -> FigureBox | None:
        """
        Drop an unusable figure box instead of failing the whole page.

        :param value: raw figure.
        :param handler: the regular validation step.
        :return: the box, or ``None`` if it is malformed.
        """
        try:
            return handler(value)
        except ValueError:
            return None


class ExtractedAnswer(BaseModel):
    """One answer found on an answers page."""

    number: str
    text: str


class PageExtraction(BaseModel):
    """Structured result of the vision model for one page."""

    page_kind: PageKind
    markdown_text: str
    exercises: list[ExtractedExercise] = Field(default_factory=list)
    answers: list[ExtractedAnswer] = Field(default_factory=list)


class SolveResult(BaseModel):
    """An independent solution of a task."""

    answer: str
    solution: str | None = None
