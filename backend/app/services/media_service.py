import uuid
from pathlib import PurePosixPath

from sqlmodel.ext.asyncio.session import AsyncSession

from app.dal.checking_query import CheckingQuery
from app.dal.exercise_query import ExerciseQuery
from app.libs.storage.protocol import Storage
from app.services.access_service import AccessService
from app.services.actor import Actor
from app.services.dto.checking import FileRef
from app.services.errors import NotFoundError, PermissionDenied, ValidationError
from app.services.permissions import Perm

MAX_UPLOAD_BYTES = 20 * 1024 * 1024
_EXTENSIONS = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
    "audio/ogg": ".ogg",
    "audio/mpeg": ".mp3",
    "audio/mp4": ".m4a",
}


class MediaService:
    """
    Stores what a child sends and reads files for people allowed to see them.

    Reading checks the key: a child reads the pictures of their own tasks, a
    parent reads the pictures of the family's tasks and the family's
    submissions.
    """

    def __init__(self, session: AsyncSession, storage: Storage) -> None:
        self.storage = storage
        self.access = AccessService(session)
        self.checking = CheckingQuery(session)
        self.exercises = ExerciseQuery(session)

    async def store_submission_file(
        self, actor: Actor, content: bytes, mime: str
    ) -> FileRef:
        """
        Store a photo or a recording a child sent.

        :param actor: the child.
        :param content: file bytes.
        :param mime: media type; images and ogg/mp3/m4a audio are accepted.
        :raises ValidationError: if the file is empty, too big or of a bad type.
        :return: the stored file's reference.
        """
        family_id = self._family(actor)
        await self.access.require(actor, family_id, Perm.SUBMISSION_CREATE_OWN)
        if not content or len(content) > MAX_UPLOAD_BYTES:
            raise ValidationError("the file is empty or too big")
        extension = _EXTENSIONS.get(mime)
        if extension is None:
            raise ValidationError(f"unsupported file type {mime}")
        key = f"submissions/{family_id}/{actor.user_id}/{uuid.uuid4().hex}{extension}"
        await self.storage.put(key, content, mime)
        return FileRef(storage_key=key, mime=mime)

    async def read(self, actor: Actor, key: str) -> bytes:
        """
        Read a stored file the actor may see.

        :param actor: child or parent.
        :param key: storage key.
        :raises NotFoundError: if the actor may not see such a file.
        :return: file content.
        """
        family_id = self._family(actor)
        await self.access.require_member(actor, family_id)
        if not await self._allowed(actor, family_id, key):
            raise NotFoundError("file")
        return await self.storage.get(key)

    async def _may_see_answers(self, actor: Actor, family_id: uuid.UUID) -> bool:
        try:
            await self.access.require(actor, family_id, Perm.CONTENT_MANAGE)
        except PermissionDenied:
            return False
        return True

    async def _allowed(self, actor: Actor, family_id: uuid.UUID, key: str) -> bool:
        if PurePosixPath(key).is_absolute() or ".." in PurePosixPath(key).parts:
            return False
        answers = await self._may_see_answers(actor, family_id)
        if await self.exercises.media_visible(key, family_id, include_answer=answers):
            return True
        if await self.checking.file_in_family(key, family_id):
            return True
        return False

    @staticmethod
    def _family(actor: Actor) -> uuid.UUID:
        if actor.family_id is None or actor.user_id is None:
            raise NotFoundError("family")
        return actor.family_id
