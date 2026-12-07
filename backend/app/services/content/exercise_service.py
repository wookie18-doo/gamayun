import builtins
import uuid
from collections.abc import Collection, Iterable, Sequence
from functools import partial
from pathlib import PurePosixPath
from typing import Any

from loguru import logger
from pydantic import ValidationError as PydanticValidationError
from sqlmodel.ext.asyncio.session import AsyncSession

from app.config.settings import settings
from app.dal.book_query import BookQuery
from app.dal.exercise_query import ExerciseQuery, ExerciseSelection
from app.dal.subject_query import SubjectQuery
from app.db.sql.models.enums import ExerciseOrigin, ExerciseStatus
from app.db.sql.models.exercise import Exercise
from app.libs.jobs.dispatcher import JobDispatcher
from app.libs.storage.protocol import Storage
from app.services.access_service import AccessService
from app.services.actor import Actor
from app.services.after_commit import register_after_commit
from app.services.content.mapper import ExerciseMapper
from app.services.content.media_upload import prepare_uploads
from app.services.dto.exercise import (
    NEEDS_ANSWER_KEY,
    ExerciseDTO,
    ExerciseFilters,
    ExerciseUpdate,
    answer_needs_input,
)
from app.services.errors import (
    ConflictError,
    NotFoundError,
    PermissionDenied,
    ValidationError,
)
from app.services.permissions import Perm
from app.services.subjects.registry import SubjectRegistry

EMBED_JOB = "content.embed_retelling_text"
_MB = 1024 * 1024
# Not in any week, so a parent may still change their type and pictures
_REVIEWABLE = (ExerciseStatus.CANDIDATE, ExerciseStatus.REJECTED)
_NOT_NULLABLE = ("body", "hints", "level", "grade", "track", "language")


class ExerciseService:
    """
    Business logic for reviewing and editing exercises.

    Every method needs ``content:manage``. Reads go through
    ``ExerciseQuery.visible_to``; approving, rejecting and deleting touch
    only the actor's own family's exercises.
    """

    def __init__(
        self,
        session: AsyncSession,
        storage: Storage,
        registry: SubjectRegistry,
        jobs: JobDispatcher | None = None,
    ) -> None:
        self.session = session
        self.storage = storage
        self.registry = registry
        self.jobs = jobs
        self.exercises = ExerciseQuery(session)
        self.books = BookQuery(session)
        self.catalog = SubjectQuery(session)
        self.access = AccessService(session)
        self.mapper = ExerciseMapper(session)

    async def list(
        self, actor: Actor, filters: ExerciseFilters | None = None
    ) -> builtins.list[ExerciseDTO]:
        """
        List the exercises visible to the actor's family.

        :param actor: parent of any family.
        :param filters: optional filters, ANDed.
        :return: exercises ordered by book and number.
        """
        family_id = await self._authorize(actor)
        filters = filters or ExerciseFilters()
        selection = await self._selection(filters)
        if selection is None:
            return []
        rows = await self.exercises.list_visible(
            family_id, selection, limit=filters.limit, offset=filters.offset
        )
        return await self.mapper.to_dtos(rows)

    async def get(self, actor: Actor, exercise_id: uuid.UUID) -> ExerciseDTO:
        """
        Read an exercise visible to the actor's family.

        :param actor: parent of any family.
        :param exercise_id: exercise id.
        :raises NotFoundError: if it is not visible.
        :return: the exercise.
        """
        family_id = await self._authorize(actor)
        exercise = await self._visible(exercise_id, family_id)
        return (await self.mapper.to_dtos([exercise]))[0]

    async def update(
        self, actor: Actor, exercise_id: uuid.UUID, changes: ExerciseUpdate
    ) -> ExerciseDTO:
        """
        Edit an exercise: in place if it is the family's, else on a copy.

        A visible exercise of another family (from a public book) is left
        untouched; the edit goes to a new candidate with ``origin=edited``,
        owned by the actor's family and pointing at the source.

        A new ``task_type_code`` (same subject) needs a new ``body`` and is
        limited to candidates and rejected exercises of the family; without an
        ``answer`` the exercise is flagged as needing one.

        :param actor: parent of any family.
        :param exercise_id: exercise to edit.
        :param changes: fields to change; only the set ones are applied.
        :raises NotFoundError: if it is not visible.
        :raises ConflictError: if an approved exercise of the family changes type.
        :raises ValidationError: if the new type, body, answer or topic is invalid.
        :return: the edited exercise or its copy.
        """
        family_id = await self._authorize(actor)
        source = await self._visible(exercise_id, family_id)
        values = changes.model_dump(exclude_unset=True)
        type_code = values.pop("task_type_code", None)
        type_id = await self._retype(source, family_id, type_code, values)
        await self._validate(source, values, type_code if type_id is not None else None)
        if type_id is not None:
            values["task_type_id"] = type_id
        change_topic = "topic_code" in values
        topic_id = await self._topic_id(
            source.subject_id, values.pop("topic_code", None)
        )
        target = (
            source
            if source.family_id == family_id
            else await self._copy_for(source, family_id)
        )
        if change_topic:
            target.topic_id = topic_id
        for field, value in values.items():
            setattr(target, field, value)
        await self.session.flush()
        await self._reembed_if_retelling(target, "body" in values or target is not source)
        return (await self.mapper.to_dtos([target]))[0]

    async def bulk_approve(
        self, actor: Actor, ids: Collection[uuid.UUID]
    ) -> builtins.list[ExerciseDTO]:
        """
        Approve candidates, or rejected exercises after a correction.

        :param actor: parent of the owner family.
        :param ids: exercises to approve; approved ones are kept as they are.
        :raises NotFoundError: if an id is unknown or another family's.
        :raises ValidationError: if an exercise still has no answer.
        :return: the exercises after the change.
        """
        family_id = await self._authorize(actor)
        rows = await self._own(ids, family_id)
        pictured = {
            m.exercise_id
            for m in await self.exercises.media.list_by_exercises(
                [row.id for row in rows], answer=True
            )
        }
        for row in rows:
            if answer_needs_input(row.answer, has_answer_media=row.id in pictured):
                raise ValidationError("set an answer before approving")
        for row in rows:
            row.status = ExerciseStatus.APPROVED
        await self.session.flush()
        await self._settle_books((row.book_id for row in rows), family_id)
        return await self.mapper.to_dtos(rows)

    async def reject(
        self, actor: Actor, ids: Collection[uuid.UUID]
    ) -> builtins.list[ExerciseDTO]:
        """
        Reject candidates of the actor's family; the book may become ready.

        :param actor: parent of the owner family.
        :param ids: exercises to reject; rejected ones are kept as they are.
        :raises NotFoundError: if an id is unknown or another family's.
        :raises ConflictError: if an exercise is already approved.
        :return: the exercises after the change.
        """
        family_id = await self._authorize(actor)
        rows = await self._own(ids, family_id)
        if any(row.status == ExerciseStatus.APPROVED for row in rows):
            raise ConflictError("an approved exercise cannot be rejected")
        for row in rows:
            row.status = ExerciseStatus.REJECTED
        await self.session.flush()
        await self._settle_books((row.book_id for row in rows), family_id)
        return await self.mapper.to_dtos(rows)

    async def delete(self, actor: Actor, exercise_id: uuid.UUID) -> None:
        """
        Delete a candidate or rejected exercise with its picture files.

        :param actor: parent of the owner family.
        :param exercise_id: exercise to delete.
        :raises NotFoundError: if it is not visible.
        :raises PermissionDenied: if it is another family's.
        :raises ConflictError: if it is approved.
        """
        family_id = await self._authorize(actor)
        exercise = await self._visible(exercise_id, family_id)
        if exercise.family_id != family_id:
            raise PermissionDenied("only the owner family may delete an exercise")
        if exercise.status == ExerciseStatus.APPROVED:
            raise ConflictError("an approved exercise cannot be deleted")
        media = await self.exercises.media.list_by_exercises([exercise.id])
        keys = [m.storage_key for m in media]
        book_id = exercise.book_id
        await self.session.delete(exercise)
        await self.session.flush()
        register_after_commit(self.session, partial(self._remove_files, keys))
        await self._settle_books([book_id], family_id)

    async def _authorize(self, actor: Actor) -> uuid.UUID:
        if actor.family_id is None:
            raise NotFoundError("family")
        await self.access.require(actor, actor.family_id, Perm.CONTENT_MANAGE)
        return actor.family_id

    async def _visible(self, exercise_id: uuid.UUID, family_id: uuid.UUID) -> Exercise:
        exercise = await self.exercises.get_visible(exercise_id, family_id)
        if exercise is None:
            raise NotFoundError("exercise")
        return exercise

    async def _own(
        self, ids: Collection[uuid.UUID], family_id: uuid.UUID
    ) -> builtins.list[Exercise]:
        wanted = set(ids)
        rows = [
            row
            for row in await self.exercises.list_by_ids(wanted)
            if row.family_id == family_id
        ]
        if len(rows) != len(wanted):
            raise NotFoundError("exercise")
        return rows

    async def _selection(self, filters: ExerciseFilters) -> ExerciseSelection | None:
        subject_id: int | None = None
        if filters.subject_code is not None:
            subject = await self.catalog.get_subject_by_code(filters.subject_code)
            if subject is None:
                return None
            subject_id = subject.id
        task_type_ids: tuple[int, ...] | None = None
        if filters.task_type_code is not None:
            codes = await self.catalog.task_type_codes()
            task_type_ids = tuple(
                pk for pk, code in codes.items() if code == filters.task_type_code
            )
        return ExerciseSelection(
            book_id=filters.book_id,
            book_page_id=filters.book_page_id,
            status=filters.status,
            subject_id=subject_id,
            task_type_ids=task_type_ids,
            grade=filters.grade,
            track=filters.track,
            language=filters.language,
            text=filters.q,
        )

    async def _validate(
        self, exercise: Exercise, values: dict[str, Any], new_type: str | None = None
    ) -> None:
        subject_code = (await self.catalog.subject_codes())[exercise.subject_id]
        task_type = new_type or (await self.catalog.task_type_codes())[
            exercise.task_type_id
        ]
        try:
            module = self.registry.handler(subject_code, task_type)
        except KeyError as exc:
            raise ValidationError("this task type cannot be edited") from exc
        if any(field in values and values[field] is None for field in _NOT_NULLABLE):
            raise ValidationError("this field must not be empty")
        if "answer" in values and values["answer"] == {}:
            raise ValidationError("answer must not be empty")
        try:
            if values.get("body") is not None:
                module.kinds[task_type].model_validate(values["body"])
            answer = values.get("answer")
            schema = getattr(module, "answers", {}).get(task_type)
            if answer and not answer.get(NEEDS_ANSWER_KEY) and schema is not None:
                schema.model_validate(answer)
        except PydanticValidationError as exc:
            raise ValidationError("body or answer does not fit the task type") from exc

    async def _topic_id(self, subject_id: int, code: str | None) -> int | None:
        if code is None:
            return None
        topic_id = (await self.catalog.topic_ids(subject_id)).get(code)
        if topic_id is None:
            raise ValidationError(f"unknown topic {code}")
        return topic_id

    async def _copy_for(self, source: Exercise, family_id: uuid.UUID) -> Exercise:
        copy = await self.exercises.create(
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
            language=source.language,
            status=ExerciseStatus.CANDIDATE,
            origin=ExerciseOrigin.EDITED,
            parent_exercise_id=source.id,
            body=dict(source.body),
            answer=dict(source.answer) if source.answer is not None else None,
            solution=source.solution,
            hints=list(source.hints),
        )
        for media in await self.exercises.media.list_by_exercises([source.id]):
            suffix = PurePosixPath(media.storage_key).suffix
            prefix = "answer-" if media.is_answer else ""
            key = f"exercises/{family_id}/{copy.id}/{prefix}{media.position}{suffix}"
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
        return copy

    async def _settle_books(
        self, book_ids: Iterable[uuid.UUID | None], family_id: uuid.UUID
    ) -> None:
        for book_id in {pk for pk in book_ids if pk is not None}:
            book = await self.books.get_for_update(book_id)
            if book is not None and book.family_id == family_id:
                await self.books.settle_ready(book)

    async def _remove_files(self, keys: builtins.list[str]) -> None:
        for key in keys:
            try:
                await self.storage.delete(key)
            except Exception:
                logger.exception("cannot delete file {}", key)

    async def edit_copy(
        self,
        actor: Actor,
        exercise_id: uuid.UUID,
        changes: ExerciseUpdate,
        family_id: uuid.UUID | None = None,
    ) -> ExerciseDTO:
        """
        Edit an exercise on a new ``edited`` copy, never in place.

        Used by the week editor: an exercise that is already assigned or
        approved must not change under other weeks.

        :param actor: parent, or the system actor with ``family_id``.
        :param exercise_id: exercise to copy and change.
        :param changes: fields to change; only the set ones are applied.
        :param family_id: owner of the copy when the actor is the system.
        :raises NotFoundError: if the exercise is not visible.
        :raises ValidationError: if the new body, answer or topic is invalid.
        :return: the new candidate copy.
        """
        owner = family_id if actor.is_system else await self._authorize(actor)
        if owner is None:
            raise NotFoundError("family")
        source = await self._visible(exercise_id, owner)
        values = changes.model_dump(exclude_unset=True)
        await self._validate(source, values)
        change_topic = "topic_code" in values
        topic_id = await self._topic_id(
            source.subject_id, values.pop("topic_code", None)
        )
        copy = await self._copy_for(source, owner)
        if change_topic:
            copy.topic_id = topic_id
        for field, value in values.items():
            setattr(copy, field, value)
        await self.session.flush()
        await self._reembed_if_retelling(copy, True)
        return (await self.mapper.to_dtos([copy]))[0]

    async def _reembed_if_retelling(self, exercise: Exercise, body_changed: bool) -> None:
        if not body_changed or self.jobs is None:
            return
        subjects = await self.catalog.subject_codes()
        if subjects.get(exercise.subject_id) != "retelling":
            return
        register_after_commit(
            self.session,
            partial(self.jobs.dispatch, EMBED_JOB, str(exercise.id)),
        )

    async def _retype(
        self,
        source: Exercise,
        family_id: uuid.UUID,
        type_code: str | None,
        values: dict[str, Any],
    ) -> int | None:
        current = (await self.catalog.task_type_codes())[source.task_type_id]
        if type_code is None or type_code == current:
            return None
        if source.family_id == family_id and source.status not in _REVIEWABLE:
            raise ConflictError(
                "only a candidate or rejected exercise can change its task type"
            )
        if values.get("body") is None:
            raise ValidationError("a new task type needs a new body")
        subject_code = (await self.catalog.subject_codes())[source.subject_id]
        try:
            module = self.registry.handler(subject_code, type_code)
        except KeyError as exc:
            raise ValidationError("this task type cannot be edited") from exc
        type_id = (await self.catalog.task_type_ids(source.subject_id)).get(type_code)
        if type_id is None:
            raise ValidationError(f"unknown task type {type_code}")
        if "answer" not in values:
            has_schema = type_code in getattr(module, "answers", {})
            values["answer"] = {NEEDS_ANSWER_KEY: True} if has_schema else None
        return type_id

    async def replace_media(
        self, actor: Actor, exercise_id: uuid.UUID, files: Sequence[bytes]
    ) -> ExerciseDTO:
        """
        Replace the condition pictures of a candidate or rejected exercise.

        A public exercise of another family is changed on a private copy.
        Files no other exercise uses are removed after the commit. Answer
        pictures are left alone.

        :param actor: parent of any family.
        :param exercise_id: exercise to change.
        :param files: PNG, JPEG or WEBP pictures, in the order to show them.
        :raises NotFoundError: if the exercise is not visible.
        :raises ConflictError: if it is the family's own and already approved.
        :raises ValidationError: if the pictures are not acceptable.
        :return: the exercise or its copy with the new pictures.
        """
        return await self._replace_pictures(actor, exercise_id, files, answer=False)

    async def replace_answer_media(
        self, actor: Actor, exercise_id: uuid.UUID, files: Sequence[bytes]
    ) -> ExerciseDTO:
        """
        Replace the answer pictures of a candidate or rejected exercise.

        For a task that cannot be answered in text, such as a drawing. The
        child never receives these pictures. Same rules as ``replace_media``;
        the condition pictures are left alone.

        :param actor: parent of any family.
        :param exercise_id: exercise to change.
        :param files: PNG, JPEG or WEBP pictures, in the order to show them.
        :raises NotFoundError: if the exercise is not visible.
        :raises ConflictError: if it is the family's own and already approved.
        :raises ValidationError: if the pictures are not acceptable.
        :return: the exercise or its copy with the new answer pictures.
        """
        return await self._replace_pictures(actor, exercise_id, files, answer=True)

    async def clear_media(self, actor: Actor, exercise_id: uuid.UUID) -> ExerciseDTO:
        """
        Remove the condition pictures of a candidate or rejected exercise.

        A public exercise of another family is changed on a private copy.
        Files no other exercise uses are removed after the commit. Answer
        pictures are left alone.

        :param actor: parent of any family.
        :param exercise_id: exercise to change.
        :raises NotFoundError: if the exercise is not visible.
        :raises ConflictError: if it is the family's own and already approved.
        :return: the exercise or its copy without condition pictures.
        """
        return await self._clear_pictures(actor, exercise_id, answer=False)

    async def clear_answer_media(
        self, actor: Actor, exercise_id: uuid.UUID
    ) -> ExerciseDTO:
        """
        Remove the answer pictures of a candidate or rejected exercise.

        :param actor: parent of any family.
        :param exercise_id: exercise to change.
        :raises NotFoundError: if the exercise is not visible.
        :raises ConflictError: if it is the family's own and already approved.
        :return: the exercise or its copy without answer pictures.
        """
        return await self._clear_pictures(actor, exercise_id, answer=True)

    async def _replace_pictures(
        self,
        actor: Actor,
        exercise_id: uuid.UUID,
        files: Sequence[bytes],
        *,
        answer: bool,
    ) -> ExerciseDTO:
        source, family_id = await self._media_source(actor, exercise_id)
        uploads = prepare_uploads(files, settings.max_upload_mb * _MB)
        target = await self._media_target(source, family_id)
        await self._reembed_if_retelling(target, target is not source)
        old = await self._drop_media(target, answer=answer)
        prefix = "answer-" if answer else ""
        for position, upload in enumerate(uploads):
            key = (
                f"exercises/{family_id}/{target.id}/"
                f"{prefix}{position}-{uuid.uuid4().hex[:8]}{upload.suffix}"
            )
            await self.storage.put(key, upload.data, upload.mime)
            await self.exercises.media.create(
                exercise_id=target.id,
                position=position,
                storage_key=key,
                mime=upload.mime,
                is_answer=answer,
            )
        await self._forget_files(old)
        return (await self.mapper.to_dtos([target]))[0]

    async def _clear_pictures(
        self, actor: Actor, exercise_id: uuid.UUID, *, answer: bool
    ) -> ExerciseDTO:
        source, family_id = await self._media_source(actor, exercise_id)
        target = await self._media_target(source, family_id)
        await self._reembed_if_retelling(target, target is not source)
        await self._forget_files(await self._drop_media(target, answer=answer))
        return (await self.mapper.to_dtos([target]))[0]

    async def _media_source(
        self, actor: Actor, exercise_id: uuid.UUID
    ) -> tuple[Exercise, uuid.UUID]:
        family_id = await self._authorize(actor)
        source = await self._visible(exercise_id, family_id)
        own = source.family_id == family_id
        if own:
            # Lock the row so two edits, or an edit and an approval, serialize
            source = await self.exercises.get_for_update(source.id) or source
        if own and source.status not in _REVIEWABLE:
            raise ConflictError(
                "only a candidate or rejected exercise can change its media"
            )
        return source, family_id

    async def _media_target(self, source: Exercise, family_id: uuid.UUID) -> Exercise:
        if source.family_id == family_id:
            return source
        return await self._copy_for(source, family_id)

    async def _drop_media(
        self, exercise: Exercise, *, answer: bool
    ) -> builtins.list[str]:
        rows = await self.exercises.media.list_by_exercises(
            [exercise.id], answer=answer
        )
        await self.exercises.media.delete_by_exercises([exercise.id], answer=answer)
        return [row.storage_key for row in rows]

    async def _forget_files(self, keys: builtins.list[str]) -> None:
        await self.session.flush()
        unused = set(keys) - await self.exercises.media.keys_in_use(keys)
        register_after_commit(
            self.session, partial(self._remove_files, sorted(unused))
        )
