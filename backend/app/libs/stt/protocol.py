from typing import Protocol


class SpeechToText(Protocol):
    """Turns a voice recording into text."""

    async def transcribe(self, audio: bytes, *, language: str, mime: str) -> str:
        """
        Transcribe a recording.

        :param audio: file content.
        :param language: language code of the speech, passed explicitly.
        :param mime: media type of the file.
        :raises SpeechToTextError: if the call fails.
        :return: the transcript.
        """
        ...
