import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import PurePosixPath
from typing import Any

from pydantic import ValidationError as PydanticValidationError
from sqlalchemy.exc import IntegrityError
from sqlmodel.ext.asyncio.session import AsyncSession

from app.config.settings import Settings
from app.dal.exercise_query import ExerciseQuery
from app.dal.subject_query import SubjectQuery
from app.db.sql.models.enums import ExerciseOrigin, ExerciseStatus, Language
from app.db.sql.models.exercise import Exercise
from app.libs.storage.protocol import Storage
from app.libs.translation.errors import TranslationError
from app.libs.translation.protocol import Translator
from app.services.access_service import AccessService
from app.services.actor import Actor
from app.services.content.mapper import ExerciseMapper
from app.services.content.translation_markup import (
    PROTECT_TAG,
    protect,
    unprotect,
)
from app.services.dto.exercise import ExerciseDTO, answer_needs_input
from app.services.errors import (
    ConflictError,
    NotFoundError,
    ServiceUnavailableError,
    ValidationError,
)
from app.services.permissions import Perm
from app.services.subjects.base import ExerciseAnswer, ExerciseBody
from app.services.subjects.registry import SubjectRegistry


_UNIQUE_NAME = "uq_exercise_translation_of_language_family"


@dataclass(frozen=True)
class _Segment:
    """One text sent to the translator and where its translation goes."""

    scope: str
    key: str
    text: str


class TranslationService:
    """
    Machine translation of exercises into another content language.

    A translation is a new candidate exercise owned by the requesting
    family and linked to its source by ``translation_of_id``.
    """

    def __init__(
        self,
        session: AsyncSession,
        translator: Translator,
        storage: Storage,
        registry: SubjectRegistry,
        settings: Settings,
    ) -> None:
        self.session = session
        self.translator = translator
        self.storage = storage
        self.registry = registry
        self.settings = settings
        self.exercises = ExerciseQuery(session)
        self.catalog = SubjectQuery(session)
        self.access = AccessService(session)
        self.mapper = ExerciseMapper(session)

    async def translate_exercise(
        self,
        actor: Actor,
        exercise_id: uuid.UUID,
        language: str,
        *,
        family_id: uuid.UUID | None = None,
    ) -> ExerciseDTO:
        """
        Translate an exercise, or return the translation that already exists.

        :param actor: parent of a family, or the system actor.
        :param exercise_id: exercise to translate.
        :param language: target language code.
        :param family_id: owner of the translation; for the system actor.
        :raises NotFoundError: if the exercise is not visible to the family.
        :raises ValidationError: if the language or the task type cannot be
            translated, or the stored body or answer is invalid.
        :raises ServiceUnavailableError: if the translator fails.
        :return: the translation, a candidate owned by the family.
        """
        owner_id = await self._authorize(actor, family_id)
        source = await self._visible(exercise_id, owner_id)
        target = self._target_language(source, language)
        await self._require_translatable(source)
        existing = await self.exercises.list_translations(source.id, owner_id, target)
        if existing:
            return (await self.mapper.to_dtos(existing[:1]))[0]
        fields = await self._translated_fields(source, target)
        copy, created = await self._create(source, owner_id, target, fields)
        if created:
            await self._copy_media(source, copy)
        return (await self.mapper.to_dtos([copy]))[0]

    async def list_translations(
        self, actor: Actor, exercise_id: uuid.UUID
    ) -> list[ExerciseDTO]:
        """
        List the translations of an exercise visible to the actor's family.

        :param actor: parent of a family, or the system actor.
        :param exercise_id: translated exercise.
        :raises NotFoundError: if the exercise is not visible.
        :return: translations ordered by language.
        """
        family_id = await self._authorize(actor, None)
        source = await self._visible(exercise_id, family_id)
        rows = await self.exercises.list_translations(source.id, family_id)
        return await self.mapper.to_dtos(rows)

    async def _authorize(self, actor: Actor, family_id: uuid.UUID | None) -> uuid.UUID:
        owner_id = family_id or actor.family_id
        if owner_id is None:
            if actor.is_system:
                raise ValidationError("family_id is required for the system actor")
            raise NotFoundError("family")
        await self.access.require(actor, owner_id, Perm.CONTENT_MANAGE)
        return owner_id

    async def _visible(self, exercise_id: uuid.UUID, family_id: uuid.UUID) -> Exercise:
        exercise = await self.exercises.get_visible(exercise_id, family_id)
        if exercise is None:
            raise NotFoundError("exercise")
        return exercise

    def _target_language(self, source: Exercise, language: str) -> Language:
        if language not in self.settings.supported_languages:
            raise ValidationError(f"language {language!r} is not supported")
        try:
            target = Language(language)
        except ValueError as exc:
            raise ValidationError(f"language {language!r} is not supported") from exc
        if target == source.language:
            raise ValidationError("the exercise is already in this language")
        return target

    async def _require_translatable(self, source: Exercise) -> None:
        task_type = await self.catalog.get_task_type(source.task_type_id)
        if task_type is None or not task_type.translatable:
            raise ValidationError("this task type cannot be translated")

    async def _translated_fields(
        self, source: Exercise, target: Language
    ) -> dict[str, Any]:
        subject_code = (await self.catalog.subject_codes())[source.subject_id]
        task_type = (await self.catalog.task_type_codes())[source.task_type_id]
        try:
            module = self.registry.handler(subject_code, task_type)
        except KeyError as exc:
            raise ValidationError("this task type cannot be translated") from exc
        try:
            body = module.kinds[task_type].model_validate(source.body)
        except PydanticValidationError as exc:
            raise ValidationError("body does not fit the task type") from exc
        answer = self._answer_model(module, task_type, source.answer)
        segments = self._segments(source, body, answer)
        translated = await self._translate(segments, source.language, target)
        by_scope: dict[str, dict[str, str]] = {}
        for segment, text in zip(segments, translated, strict=True):
            by_scope.setdefault(segment.scope, {})[segment.key] = text
        new_body = (
            body.with_translated(by_scope["body"]).model_dump(
                mode="json", exclude_unset=True
            )
            if "body" in by_scope
            else dict(source.body)
        )
        new_answer = (
            answer.with_translated(by_scope["answer"]).model_dump(
                mode="json", exclude_unset=True
            )
            if answer is not None and "answer" in by_scope
            else (dict(source.answer) if source.answer is not None else None)
        )
        hints = list(source.hints)
        for key, text in by_scope.get("hint", {}).items():
            hints[int(key)] = text
        return {
            "body": new_body,
            "answer": new_answer,
            "solution": by_scope.get("solution", {}).get("", source.solution),
            "hints": hints,
        }

    @staticmethod
    def _answer_model(
        module: Any, task_type: str, answer: dict[str, Any] | None
    ) -> ExerciseAnswer | None:
        schema = getattr(module, "answers", {}).get(task_type)
        if schema is None or answer is None or answer_needs_input(answer):
            return None
        try:
            return schema.model_validate(answer)
        except PydanticValidationError:
            return None

    @staticmethod
    def _segments(
        source: Exercise, body: ExerciseBody, answer: ExerciseAnswer | None
    ) -> list[_Segment]:
        segments = [
            _Segment("body", key, text)
            for key, text in body.translatable_texts().items()
        ]
        if answer is not None:
            segments += [
                _Segment("answer", key, text)
                for key, text in answer.translatable_texts().items()
            ]
        if source.solution and source.solution.strip():
            segments.append(_Segment("solution", "", source.solution))
        segments += [
            _Segment("hint", str(index), hint)
            for index, hint in enumerate(source.hints)
            if hint.strip()
        ]
        return segments

    async def _translate(
        self,
        segments: list[_Segment],
        source_lang: Language,
        target_lang: Language,
    ) -> list[str]:
        if not segments:
            return []
        pair = f"{source_lang.value}-{target_lang.value}"
        try:
            texts = await self.translator.translate(
                [protect(segment.text) for segment in segments],
                source_lang=source_lang.value,
                target_lang=target_lang.value,
                glossary_id=self.settings.deepl_glossary_ids.get(pair),
                ignore_tags=[PROTECT_TAG],
            )
        except TranslationError as exc:
            raise ServiceUnavailableError("translation failed") from exc
        if len(texts) != len(segments):
            raise ServiceUnavailableError("translation failed")
        return [unprotect(text) for text in texts]

    async def _create(
        self,
        source: Exercise,
        family_id: uuid.UUID,
        target: Language,
        fields: dict[str, Any],
    ) -> tuple[Exercise, bool]:
        source_id = source.id
        try:
            async with self.session.begin_nested():
                created = await self.exercises.create(
                    family_id=family_id,
                    book_id=source.book_id,
                    book_page_id=source.book_page_id,
                    number_in_book=source.number_in_book,
                    subject_id=source.subject_id,
                    task_type_id=source.task_type_id,
                    topic_id=source.topic_id,
                    grade=source.grade,
                    track=source.track,
                    level=source.level,
                    language=target,
                    status=ExerciseStatus.CANDIDATE,
                    origin=ExerciseOrigin.TRANSLATED,
                    translation_of_id=source_id,
                    **fields,
                )
            return created, True
        except IntegrityError as exc:
            if _UNIQUE_NAME not in str(exc.orig):
                raise
            winners = await self.exercises.list_translations(
                source_id, family_id, target
            )
            if not winners:
                raise ConflictError("translation is not available") from exc
            return winners[0], False

    async def _copy_media(self, source: Exercise, copy: Exercise) -> None:
        for media in await self.exercises.media.list_by_exercises([source.id]):
            suffix = PurePosixPath(media.storage_key).suffix
            prefix = "answer-" if media.is_answer else ""
            key = (
                f"exercises/{copy.family_id}/{copy.id}/{prefix}{media.position}{suffix}"
            )
            await self.storage.put(
                key, await self.storage.get(media.storage_key), media.mime
            )
            await self.exercises.media.create(
                exercise_id=copy.id,
                position=media.position,
                storage_key=key,
                mime=media.mime,
                is_answer=media.is_answer,
            )

    async def translate_texts(
        self, texts: Sequence[str], source_lang: Language, target_lang: Language
    ) -> list[str]:
        """
        Translate plain texts, such as the pages of a book.

        Numbers and formulas are protected like in exercises.

        :param texts: texts to translate.
        :param source_lang: language of the texts.
        :param target_lang: language to translate into.
        :raises ServiceUnavailableError: if the translator fails.
        :return: translations in the same order.
        """
        segments = [_Segment(scope="text", key=str(index), text=text) for index, text in enumerate(texts)]
        return await self._translate(segments, source_lang, target_lang)

