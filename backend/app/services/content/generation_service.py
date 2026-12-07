import json
import random
import uuid
from functools import partial, reduce
from operator import or_
from typing import Annotated, Any, Literal

from pydantic import BaseModel, Field, create_model
from pydantic import ValidationError as SchemaError
from sqlmodel.ext.asyncio.session import AsyncSession

from app.config.settings import settings
from app.dal.exercise_query import ExerciseQuery
from app.dal.subject_query import SubjectQuery
from app.db.sql.models.enums import ExerciseOrigin, ExerciseStatus, Grade, Language, Track
from app.db.sql.models.exercise import Exercise
from app.libs.jobs.dispatcher import JobDispatcher
from app.libs.llm.errors import LLMError
from app.libs.llm.protocol import LLMClient
from app.services.access_service import AccessService
from app.services.actor import Actor
from app.services.after_commit import register_after_commit
from app.services.content.exercise_service import EMBED_JOB
from app.services.content.mapper import ExerciseMapper
from app.services.dto.exercise import ExerciseDTO
from app.services.errors import NotFoundError, ServiceUnavailableError, ValidationError
from app.services.permissions import Perm
from app.services.planning.planner import Slot
from app.services.subjects.base import (
    ExerciseBody,
    ExerciseDraft,
    GenerateRequest,
    SubjectModule,
)
from app.services.subjects.media import MediaMaker
from app.services.subjects.prompts import render_prompt
from app.services.subjects.registry import SubjectRegistry

EXAMPLES = 5
ATTEMPTS = 3
_SEED_LIMIT = 2**31


class GenerationService:
    """
    Grows the base with new exercises written by the subject modules.

    A generated exercise is a candidate owned by the requesting family; it
    joins the base when a parent approves a week that uses it. Up to five
    approved exercises of the same kind show the generator the style, and
    exact duplicates are retried.
    """

    def __init__(
        self,
        session: AsyncSession,
        registry: SubjectRegistry,
        media: MediaMaker,
        jobs: JobDispatcher | None = None,
        rng: random.Random | None = None,
        *,
        llm: LLMClient | None = None,
    ) -> None:
        self.session = session
        self.registry = registry
        self.media = media
        self.jobs = jobs
        self.llm = llm
        self.rng = rng or random.Random()  # noqa: S311  # not security-related
        self.exercises = ExerciseQuery(session)
        self.catalog = SubjectQuery(session)
        self.access = AccessService(session)
        self.mapper = ExerciseMapper(session)

    async def variant(
        self,
        actor: Actor,
        seed_exercise_id: uuid.UUID,
        *,
        hint: str | None = None,
        level_delta: int = 0,
        family_id: uuid.UUID | None = None,
    ) -> ExerciseDTO:
        """
        Write a new exercise in the manner of an existing one.

        :param actor: parent, or the system actor with ``family_id``.
        :param seed_exercise_id: exercise to take as the pattern.
        :param hint: wish passed to the generator, e.g. "easier".
        :param level_delta: change of the difficulty level, -9 to 9.
        :param family_id: owner of the result when the actor is the system.
        :raises NotFoundError: if the pattern is not visible to the family.
        :raises ValidationError: if the module cannot produce a valid exercise.
        :return: the new candidate exercise.
        """
        owner = await self._owner(actor, family_id)
        seed = await self.exercises.get_visible(seed_exercise_id, owner)
        if seed is None:
            raise NotFoundError("exercise")
        subjects = await self.catalog.subject_codes()
        types = await self.catalog.task_type_codes()
        topics = await self.catalog.topic_codes()
        created = await self._generate(
            owner,
            subject_code=subjects[seed.subject_id],
            type_code=types[seed.task_type_id],
            topic_code=topics.get(seed.topic_id) if seed.topic_id is not None else None,
            grade=seed.grade,
            track=seed.track,
            level=min(10, max(1, seed.level + level_delta)),
            language=seed.language,
            note=hint,
            seed=seed,
        )
        return (await self.mapper.to_dtos([created]))[0]

    async def generate_for_slot(
        self, family_id: uuid.UUID, slot: Slot, note: str | None = None
    ) -> uuid.UUID | None:
        """
        Write an exercise for a week slot the base could not fill.

        Implements the planner's ``SlotGenerator``; failures leave the slot
        unfilled instead of failing the whole draft.

        :param family_id: family that will own the exercise.
        :param slot: what the slot looks for.
        :param note: wish of the parent.
        :return: id of the new exercise, or ``None`` if generation failed.
        """
        subjects = await self.catalog.subject_codes()
        types = await self.catalog.task_type_codes()
        topics = await self.catalog.topic_codes()
        try:
            created = await self._generate(
                family_id,
                subject_code=subjects[slot.subject_id],
                type_code=types[slot.task_type_id],
                topic_code=topics.get(slot.topic_id) if slot.topic_id is not None else None,
                grade=slot.grade,
                track=slot.track,
                level=slot.level,
                language=slot.language,
                note=note,
                seed=None,
            )
        except (ValidationError, NotFoundError, ServiceUnavailableError):
            return None
        return created.id

    async def _generate(
        self,
        family_id: uuid.UUID,
        *,
        subject_code: str,
        type_code: str,
        topic_code: str | None,
        grade: Grade,
        track: Track,
        level: int,
        language: Language,
        note: str | None,
        seed: Exercise | None,
    ) -> Exercise:
        subject = await self.catalog.get_subject_by_code(subject_code)
        if subject is None or subject.id is None:
            raise NotFoundError("subject")
        type_id = (await self.catalog.task_type_ids(subject.id)).get(type_code)
        if type_id is None:
            raise NotFoundError("task type")
        topic_id = (
            (await self.catalog.topic_ids(subject.id)).get(topic_code)
            if topic_code
            else None
        )
        try:
            module = self.registry.handler(subject_code, type_code)
        except KeyError as exc:
            raise ValidationError(f"no module for {subject_code}/{type_code}") from exc
        examples = [
            module.render(item).text
            for item in await self.exercises.examples(
                family_id,
                subject_id=subject.id,
                task_type_id=type_id,
                topic_id=topic_id,
                grade=grade,
                track=track,
                language=language,
                limit=EXAMPLES,
            )
        ]
        for _ in range(ATTEMPTS):
            draft = await self._write(
                module,
                GenerateRequest(
                    task_type_code=type_code,
                    topic_code=topic_code,
                    topic_id=topic_id,
                    grade=grade,
                    track=track,
                    level=level,
                    language=language,
                    hint=note,
                    note=note,
                    seed_exercise=seed,
                    family_id=family_id,
                    seed=self.rng.randrange(_SEED_LIMIT),
                    examples=examples,
                ),
            )
            self._validate(module, type_code, draft)
            if not await self.exercises.has_same_body(family_id, type_id, draft.body):
                return await self._store(
                    family_id, subject.id, type_id, topic_id, draft, seed, subject_code
                )
        raise ValidationError("the generator only produced duplicates")

    @staticmethod
    async def _write(module: SubjectModule, request: GenerateRequest) -> ExerciseDraft:
        try:
            return await module.generate(request)
        except LLMError as exc:
            raise ServiceUnavailableError("generation failed") from exc

    @staticmethod
    def _validate(module: object, type_code: str, draft: ExerciseDraft) -> None:
        kinds = getattr(module, "kinds", {})
        answers = getattr(module, "answers", {})
        try:
            kinds[type_code].model_validate(draft.body)
            if draft.answer is not None and type_code in answers:
                answers[type_code].model_validate(draft.answer)
        except ValueError as exc:
            raise ValidationError("the generated exercise is invalid") from exc

    async def _store(
        self,
        family_id: uuid.UUID,
        subject_id: int,
        type_id: int,
        topic_id: int | None,
        draft: ExerciseDraft,
        seed: Exercise | None,
        subject_code: str,
    ) -> Exercise:
        exercise = await self.exercises.create(
            family_id=family_id,
            subject_id=subject_id,
            task_type_id=type_id,
            topic_id=topic_id,
            grade=draft.grade,
            track=draft.track,
            level=draft.level,
            language=draft.language,
            status=ExerciseStatus.CANDIDATE,
            origin=ExerciseOrigin.GENERATED,
            parent_exercise_id=seed.id if seed is not None else None,
            body=draft.body,
            answer=draft.answer,
            solution=draft.solution,
            hints=list(draft.hints),
        )
        for stored in await self.media.make(family_id, exercise.id, draft.media):
            await self.exercises.media.create(
                exercise_id=exercise.id,
                position=stored.position,
                storage_key=stored.storage_key,
                mime=stored.mime,
            )
        if subject_code == "retelling" and self.jobs is not None:
            register_after_commit(
                self.session, partial(self.jobs.dispatch, EMBED_JOB, str(exercise.id))
            )
        return exercise

    async def _owner(self, actor: Actor, family_id: uuid.UUID | None) -> uuid.UUID:
        if actor.is_system:
            if family_id is None:
                raise NotFoundError("family")
            return family_id
        if actor.family_id is None:
            raise NotFoundError("family")
        await self.access.require(actor, actor.family_id, Perm.CONTENT_MANAGE)
        return actor.family_id

    async def from_prompt(
        self,
        actor: Actor,
        *,
        subject_code: str,
        prompt: str,
        count: int,
        grade: Grade,
        track: Track,
        level: int,
        language: Language,
        task_type_code: str | None = None,
    ) -> list[ExerciseDTO]:
        """
        Write exercises from the parent's own instruction.

        The prompt replaces the subject template; only the body and answer
        schemas of the task types still constrain the result. Invalid and
        duplicate items are dropped.

        :param actor: parent of the family.
        :param subject_code: subject of the exercises.
        :param prompt: what the parent wants.
        :param count: how many exercises to ask for.
        :param grade: grade of the exercises.
        :param track: difficulty track.
        :param level: difficulty level, 1 to 10.
        :param language: language of the exercises.
        :param task_type_code: restrict the result to one task type.
        :raises NotFoundError: if the subject is unknown.
        :raises ValidationError: if the subject or task type is unsupported or
            nothing usable was produced.
        :raises ServiceUnavailableError: if the LLM is not configured or fails.
        :return: the new candidate exercises.
        """
        owner = await self._owner(actor, None)
        if self.llm is None:
            raise ServiceUnavailableError("generation is not configured")
        subject = await self.catalog.get_subject_by_code(subject_code)
        if subject is None or subject.id is None:
            raise NotFoundError("subject")
        module = self._prompt_module(subject_code)
        kinds = {
            code: body
            for code, body in module.kinds.items()
            if (subject_code, code) not in _PROMPT_EXCLUDED
        }
        if task_type_code is not None:
            if task_type_code not in kinds:
                raise ValidationError(f"task type {task_type_code} is not supported")
            kinds = {task_type_code: kinds[task_type_code]}
        if not kinds:
            raise ValidationError(f"subject {subject_code} is not supported")
        answers = getattr(module, "answers", {})
        try:
            batch = await self.llm.complete_json(
                model=settings.llm_model_generate,
                system=render_prompt(
                    "custom_generate.md.j2",
                    subject=subject_code,
                    grade=grade.value,
                    level=level,
                    language=language.value,
                    count=count,
                    single=task_type_code,
                    kinds=[
                        {
                            "code": code,
                            "body": json.dumps(body.model_json_schema()),
                            "answer": json.dumps(answers[code].model_json_schema())
                            if code in answers
                            else None,
                        }
                        for code, body in kinds.items()
                    ],
                ),
                user=prompt,
                schema=_prompt_batch(kinds, answers, count),
                purpose=f"{subject_code}.prompt",
                family_id=owner,
            )
        except LLMError as exc:
            raise ServiceUnavailableError("generation failed") from exc
        type_ids = await self.catalog.task_type_ids(subject.id)
        created: list[Exercise] = []
        for raw in batch.model_dump()["exercises"][:count]:
            item = PromptItem.model_validate(raw)
            exercise = await self._store_prompted(
                owner=owner,
                subject_id=subject.id,
                subject_code=subject_code,
                module=module,
                type_ids=type_ids,
                kinds=kinds,
                item=item,
                grade=grade,
                track=track,
                level=level,
                language=language,
            )
            if exercise is not None:
                created.append(exercise)
        if not created:
            raise ValidationError("the generator produced no usable exercises")
        return await self.mapper.to_dtos(created)

    def _prompt_module(self, subject_code: str) -> SubjectModule:
        try:
            return self.registry.get(subject_code)
        except KeyError as exc:
            raise ValidationError(f"subject {subject_code} is not supported") from exc

    async def _store_prompted(
        self,
        *,
        owner: uuid.UUID,
        subject_id: int,
        subject_code: str,
        module: SubjectModule,
        type_ids: dict[str, int],
        kinds: dict[str, type[ExerciseBody]],
        item: PromptItem,
        grade: Grade,
        track: Track,
        level: int,
        language: Language,
    ) -> Exercise | None:
        type_id = type_ids.get(item.task_type_code)
        answers = getattr(module, "answers", {})
        code = item.task_type_code
        if type_id is None or code not in kinds:
            return None
        if (code in answers) != (item.answer is not None):
            return None
        try:
            body = kinds[code].model_validate(item.body).model_dump(exclude_none=True)
            answer = (
                answers[code].model_validate(item.answer).model_dump(exclude_none=True)
                if item.answer is not None
                else None
            )
        except SchemaError:
            return None
        if await self.exercises.has_same_body(owner, type_id, body):
            return None
        draft = ExerciseDraft(
            task_type_code=code,
            body=body,
            answer=answer,
            solution=item.solution,
            hints=item.hints[:3],
            level=level,
            grade=grade,
            track=track,
            language=language,
        )
        return await self._store(
            owner, subject_id, type_id, None, draft, None, subject_code
        )


class PromptItem(BaseModel):
    """One exercise as the LLM writes it from a parent's prompt."""

    task_type_code: str
    body: dict[str, Any]
    answer: dict[str, Any] | None = None
    solution: str | None = None
    hints: list[str] = Field(default_factory=list)


def _prompt_batch(
    kinds: dict[str, type[ExerciseBody]],
    answers: dict[str, Any],
    count: int,
) -> type[BaseModel]:
    # A free-form dict makes the model answer {}, so spell out every field
    items: list[type[BaseModel]] = []
    for code, body in kinds.items():
        fields: dict[str, Any] = {
            "task_type_code": (Literal[code], ...),
            "body": (body, ...),
            "solution": (str, ...),
            "hints": (list[str], Field(default_factory=list, max_length=3)),
        }
        fields["answer"] = (answers[code], ...) if code in answers else (None, None)
        items.append(create_model(f"{code.title().replace('_', '')}Item", **fields))
    item_type: Any = items[0]
    if len(items) > 1:
        item_type = Annotated[
            reduce(or_, items), Field(discriminator="task_type_code")
        ]
    return create_model(
        "PromptBatch",
        exercises=(list[item_type], Field(min_length=1, max_length=count)),
    )


# Kinds that need pictures or uploaded media a prompt cannot supply.
_PROMPT_EXCLUDED = frozenset(
    {
        ("math", "partition"),
        ("math", "geometry"),
        ("copybook", "letter"),
        ("copybook", "joining"),
        ("copybook", "word"),
        ("drawing", "copy_picture"),
    }
)
