from sqlmodel.ext.asyncio.session import AsyncSession

from app.dal.exercise_query import ExerciseQuery
from app.dal.subject_query import SubjectQuery
from app.db.sql.models.enums import ExerciseOrigin, ExerciseStatus, Grade, Language
from app.libs.imaging.photos import compress_photo
from app.libs.storage.protocol import Storage
from app.services.access_service import AccessService
from app.services.actor import Actor
from app.services.content.mapper import ExerciseMapper
from app.services.dto.exercise import ExerciseDTO
from app.services.errors import NotFoundError, ValidationError
from app.services.permissions import Perm
from app.services.subjects.drawing import DrawingBody

SUBJECT = "drawing"
TASK_TYPE = "copy_picture"
JPEG = "image/jpeg"


class DrawingService:
    """
    The library of pictures children copy in the drawing subject.

    A picture a parent uploads becomes an approved exercise of the family at
    once; the planner picks it like any other task.
    """

    def __init__(self, session: AsyncSession, storage: Storage) -> None:
        self.session = session
        self.storage = storage
        self.exercises = ExerciseQuery(session)
        self.catalog = SubjectQuery(session)
        self.access = AccessService(session)
        self.mapper = ExerciseMapper(session)

    async def upload(
        self,
        actor: Actor,
        content: bytes,
        *,
        title: str,
        level: int,
        grade: Grade,
        language: Language,
        instruction: str = "",
    ) -> ExerciseDTO:
        """
        Add a picture to the family's drawing library.

        :param actor: parent of the family.
        :param content: image bytes in any common format.
        :param title: short name of the picture.
        :param level: difficulty from 1 to 10.
        :param grade: grade the picture suits.
        :param language: language of the title and the instruction.
        :param instruction: optional instruction instead of the default one.
        :raises NotFoundError: if the actor has no family.
        :raises ValidationError: if the image cannot be read or the level is bad.
        :return: the new approved exercise.
        """
        if actor.family_id is None:
            raise NotFoundError("family")
        await self.access.require(actor, actor.family_id, Perm.CONTENT_MANAGE)
        if not 1 <= level <= 10:  # noqa: PLR2004
            raise ValidationError("level must be 1..10")
        try:
            body = DrawingBody(title=title.strip(), instruction=instruction.strip())
        except ValueError as exc:
            raise ValidationError("bad title or instruction") from exc
        try:
            image = compress_photo(content)
        except Exception as exc:
            raise ValidationError("the file is not a readable image") from exc
        subject = await self.catalog.get_subject_by_code(SUBJECT)
        if subject is None or subject.id is None:
            raise NotFoundError("subject")
        type_id = (await self.catalog.task_type_ids(subject.id))[TASK_TYPE]
        exercise = await self.exercises.create(
            family_id=actor.family_id,
            subject_id=subject.id,
            task_type_id=type_id,
            grade=grade,
            language=language,
            level=level,
            status=ExerciseStatus.APPROVED,
            origin=ExerciseOrigin.BOOK,
            body=body.model_dump(mode="json"),
            answer=None,
            hints=[],
        )
        key = f"exercises/{actor.family_id}/{exercise.id}/0.jpg"
        await self.storage.put(key, image, JPEG)
        await self.exercises.media.create(
            exercise_id=exercise.id, position=0, storage_key=key, mime=JPEG
        )
        return (await self.mapper.to_dtos([exercise]))[0]

