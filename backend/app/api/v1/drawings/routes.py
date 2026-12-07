from fastapi import APIRouter, Depends, File, Form, UploadFile, status

from app.api.base.uploads import UploadLimitRoute, read_limited
from app.api.dependencies.actor import get_actor
from app.api.dependencies.content import get_drawing_service, get_file_links
from app.api.v1.exercises.schema import ExerciseRead, to_exercise_read
from app.config.settings import settings
from app.db.sql.models.enums import Grade, Language
from app.services.actor import Actor
from app.services.content.drawing_service import DrawingService
from app.services.file_links import FileLinks

router = APIRouter(route_class=UploadLimitRoute)

_MB = 1024 * 1024
_DEFAULT_LEVEL = 3


@router.post(
    "/drawings",
    response_model=ExerciseRead,
    status_code=status.HTTP_201_CREATED,
    tags=["drawings"],
)
async def upload_drawing(
    file: UploadFile = File(...),
    title: str = Form(...),
    grade: Grade = Form(...),
    language: Language = Form(...),
    level: int = Form(default=_DEFAULT_LEVEL),
    instruction: str = Form(default=""),
    actor: Actor = Depends(get_actor),
    service: DrawingService = Depends(get_drawing_service),
    links: FileLinks = Depends(get_file_links),
) -> ExerciseRead:
    """
    Add a picture to the family's drawing library.

    :param file: image, at most ``MAX_UPLOAD_MB`` megabytes.
    :param title: short name of the picture.
    :param grade: grade the picture suits.
    :param language: language of the title and instruction.
    :param level: difficulty from 1 to 10.
    :param instruction: optional instruction instead of the default one.
    :param actor: who is asking.
    :param service: drawing service.
    :param links: link builder.
    :return: the new drawing exercise.
    """
    data = await read_limited(file, settings.max_upload_mb * _MB)
    dto = await service.upload(
        actor,
        data,
        title=title,
        level=level,
        grade=grade,
        language=language,
        instruction=instruction,
    )
    return await to_exercise_read(dto, links)
