import uuid
from collections.abc import Sequence
from typing import Protocol


class Transcriber(Protocol):
    """Turns a voice recording into text."""

    async def transcribe(self, audio: bytes, *, language: str, mime: str) -> str:
        """
        Transcribe a recording.

        :param audio: file content.
        :param language: language code of the speech.
        :param mime: media type of the file.
        :return: the text.
        """
        ...


class ReviewNotifier(Protocol):
    """Tells people about checking events; called after the commit."""

    async def awaiting_review(self, submission_id: uuid.UUID) -> None:
        """
        Tell the parents a submission waits for them.

        :param submission_id: the submission.
        """
        ...

    async def result_ready(self, assignment_ids: Sequence[uuid.UUID]) -> None:
        """
        Tell the child the parent has decided.

        :param assignment_ids: tasks with a final result.
        """
        ...
