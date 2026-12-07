import builtins
import uuid
from functools import partial
from pathlib import PurePosixPath

from loguru import logger
from sqlmodel.ext.asyncio.session import AsyncSession

from app.config.settings import settings
from app.dal.book_query import BookQuery
from app.dal.exercise_query import ExerciseQuery, ExerciseSelection
from app.dal.subject_query import SubjectQuery
from app.db.sql.models.book import Book
from app.db.sql.models.enums import (
    BookVisibility,
    ExerciseStatus,
    Grade,
    Language,
    Track,
)
from app.libs.jobs.dispatcher import JobDispatcher
from app.libs.storage.protocol import Storage
from app.services.access_service import AccessService
from app.services.actor import Actor
from app.services.after_commit import register_after_commit
from app.services.content.files import detect_file_kind
from app.services.content.mapper import ExerciseMapper
from app.services.dto.book import BookChanges, BookDTO, BookPageDTO, BookScope
from app.services.errors import NotFoundError, PermissionDenied, ValidationError
from app.services.permissions import Perm

_TITLE_MAX = 300
_MAX_UPLOAD_BYTES = 100 * 1024 * 1024
_PAGE_EXERCISES_LIMIT = 500


TRANSLATE_JOB = "content.translate_book"


class BookService:
    """
    Business logic for workbooks: upload, visibility, metadata, reading.

    Every method needs ``content:manage``, so children cannot use it. Reads
    go through ``BookQuery.visible_to``; changes are limited to the owner
    family, a visible foreign public book answers ``PermissionDenied``.
    """

    def __init__(
        self, session: AsyncSession, storage: Storage, jobs: JobDispatcher
    ) -> None:
        self.session = session
        self.storage = storage
        self.jobs = jobs
        self.books = BookQuery(session)
        self.exercises = ExerciseQuery(session)
        self.catalog = SubjectQuery(session)
        self.access = AccessService(session)
        self.mapper = ExerciseMapper(session)

    async def upload(
        self,
        actor: Actor,
        data: bytes,
        filename: str,
        *,
        title: str,
        subject_code: str,
        grade: Grade,
        track: Track,
        language: Language,
        author: str | None = None,
    ) -> BookDTO:
        """
        Store an uploaded book and queue its import after commit.

        :param actor: who performs the action; needs ``content:manage``.
        :param data: file content: PDF, PNG or JPEG, detected by content.
        :param filename: client file name, informational only.
        :param title: book title.
        :param subject_code: code of an enabled subject.
        :param grade: grade of the book.
        :param track: regular or olympiad.
        :param language: language of the book.
        :param author: optional author.
        :raises ValidationError: for a bad title, file or subject.
        :return: the new book with status ``uploaded``.
        """
        family_id = self._family_id(actor)
        await self.access.require(actor, family_id, Perm.CONTENT_MANAGE)
        title = self._clean_title(title)
        kind = detect_file_kind(data)
        if kind is None:
            raise ValidationError("file must be a PDF, PNG or JPEG")
        if len(data) > _MAX_UPLOAD_BYTES:
            raise ValidationError("file is too large")
        subject = await self.catalog.get_subject_by_code(subject_code)
        if subject is None or subject.id is None:
            raise ValidationError(f"unknown subject {subject_code}")
        book_id = uuid.uuid4()
        key = f"books/{family_id}/{book_id}/source.{kind.ext}"
        book = await self.books.create(
            id=book_id,
            family_id=family_id,
            uploaded_by=actor.user_id,
            title=title,
            author=(author or "").strip()[:_TITLE_MAX] or None,
            subject_id=subject.id,
            grade=grade,
            track=track,
            language=language,
            file_key=key,
        )
        await self.storage.put(key, data, kind.mime)
        logger.info("book {} uploaded from {}", book_id, PurePosixPath(filename).name)
        register_after_commit(
            self.session,
            partial(self.jobs.dispatch, "content.import_book", str(book_id)),
        )
        return await self._dto(book)

    async def set_visibility(
        self, actor: Actor, book_id: uuid.UUID, visibility: BookVisibility
    ) -> BookDTO:
        """
        Share a book with all families or keep it in the family.

        :param actor: parent of the owner family.
        :param book_id: book to change.
        :param visibility: new visibility.
        :raises NotFoundError: if the book is not visible to the actor.
        :raises PermissionDenied: if the book is another family's.
        :return: the updated book.
        """
        return await self.patch(actor, book_id, BookChanges(visibility=visibility))

    async def update(
        self,
        actor: Actor,
        book_id: uuid.UUID,
        *,
        title: str | None = None,
        author: str | None = None,
        grade: Grade | None = None,
        track: Track | None = None,
        language: Language | None = None,
    ) -> BookDTO:
        """
        Change book metadata; ``None`` keeps a field, blank author clears it.

        :param actor: parent of the owner family.
        :param book_id: book to change.
        :param title: new title.
        :param author: new author.
        :param grade: new grade.
        :param track: new track.
        :param language: new language.
        :raises ValidationError: if the title is blank or too long.
        :return: the updated book.
        """
        changes = BookChanges(
            title=title, author=author, grade=grade, track=track, language=language
        )
        return await self.patch(actor, book_id, changes)

    async def patch(
        self, actor: Actor, book_id: uuid.UUID, changes: BookChanges
    ) -> BookDTO:
        """
        Apply visibility and metadata changes in one step.

        :param actor: parent of the owner family.
        :param book_id: book to change.
        :param changes: fields to change; ``None`` keeps a field.
        :raises NotFoundError: if the book is not visible to the actor.
        :raises PermissionDenied: if the book is another family's.
        :raises ValidationError: if the title is blank or too long.
        :return: the updated book.
        """
        book = await self._owned(actor, book_id)
        values = changes.model_dump(exclude_none=True)
        if "title" in values:
            values["title"] = self._clean_title(values["title"])
        if "author" in values:
            values["author"] = values["author"].strip()[:_TITLE_MAX] or None
        for field, value in values.items():
            setattr(book, field, value)
        if values:
            await self.session.flush()
        return await self._dto(book)

    async def delete(self, actor: Actor, book_id: uuid.UUID) -> None:
        """
        Delete a book, its pages and its not yet approved exercises.

        Approved exercises stay, they may already be assigned; their book
        reference is cleared. Storage files are removed after commit.

        :param actor: parent of the owner family.
        :param book_id: book to delete.
        """
        book = await self._owned(actor, book_id)
        keys = [book.file_key]
        keys += [p.image_key for p in await self.books.pages.list_by_book(book.id)]
        doomed = [
            e
            for e in await self.exercises.list_own_by_book(book.id, book.family_id)
            if e.status != ExerciseStatus.APPROVED
        ]
        media = await self.exercises.media.list_by_exercises([e.id for e in doomed])
        keys += [m.storage_key for m in media]
        for exercise in doomed:
            await self.session.delete(exercise)
        await self.session.flush()
        await self.books.delete(book.id)
        register_after_commit(self.session, partial(self._remove_files, keys))

    async def get(self, actor: Actor, book_id: uuid.UUID) -> BookDTO:
        """
        Read a book visible to the actor's family.

        :param actor: parent of any family.
        :param book_id: book id.
        :raises NotFoundError: if the book is not visible.
        :return: the book.
        """
        return await self._dto(await self._visible(actor, book_id))

    async def list(
        self,
        actor: Actor,
        scope: BookScope = BookScope.ALL,
        *,
        grade: Grade | None = None,
        track: Track | None = None,
        language: Language | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> builtins.list[BookDTO]:
        """
        List the books visible to the actor's family.

        :param actor: parent of any family.
        :param scope: own family's books, public books or both.
        :param grade: keep only this grade.
        :param track: keep only this track.
        :param language: keep only this language.
        :param limit: page size.
        :param offset: rows to skip.
        :return: books, newest first.
        """
        family_id = self._family_id(actor)
        await self.access.require(actor, family_id, Perm.CONTENT_MANAGE)
        own = {BookScope.FAMILY: True, BookScope.PUBLIC: False}.get(scope)
        books = await self.books.list_visible(
            family_id,
            own=own,
            grade=grade,
            track=track,
            language=language,
            limit=limit,
            offset=offset,
        )
        codes = await self.catalog.subject_codes()
        return [self._to_dto(book, codes[book.subject_id]) for book in books]

    async def get_page(
        self, actor: Actor, book_id: uuid.UUID, page_no: int
    ) -> BookPageDTO:
        """
        Read one page with the exercises extracted from it.

        :param actor: parent of any family.
        :param book_id: book id.
        :param page_no: 1-based page number.
        :raises NotFoundError: if the book or the page is not visible.
        :return: the page; exercises the family may not see are left out.
        """
        book = await self._visible(actor, book_id)
        page = await self.books.pages.get_by_no(book.id, page_no)
        if page is None:
            raise NotFoundError("page")
        rows = await self.exercises.list_visible(
            self._family_id(actor),
            ExerciseSelection(book_page_id=page.id),
            limit=_PAGE_EXERCISES_LIMIT,
        )
        return BookPageDTO(
            book_id=book.id,
            page_no=page.page_no,
            kind=page.kind,
            image_key=page.image_key,
            text=page.text,
            exercises=await self.mapper.to_dtos(rows),
        )

    async def request_translation(
        self, actor: Actor, book_id: uuid.UUID, language: str
    ) -> None:
        """
        Queue the translation of a whole book into another language.

        The work runs in the background after the commit; the translated book
        appears in the family's list as ``importing`` until it is reviewed.

        :param actor: parent of the family.
        :param book_id: book to translate; it must be visible to the family.
        :param language: target language code.
        :raises NotFoundError: if the book is not visible.
        :raises ValidationError: if the language is unsupported or the same.
        """
        book = await self._visible(actor, book_id)
        if language not in settings.supported_languages:
            raise ValidationError(f"language {language} is not supported")
        if language == book.language.value:
            raise ValidationError("the book is already in this language")
        if self.jobs is not None:
            register_after_commit(
                self.session,
                partial(
                    self.jobs.dispatch,
                    TRANSLATE_JOB,
                    str(book.id),
                    language,
                    str(self._family_id(actor)),
                ),
            )

    @staticmethod
    def _family_id(actor: Actor) -> uuid.UUID:
        if actor.family_id is None:
            raise NotFoundError("family")
        return actor.family_id

    @staticmethod
    def _clean_title(title: str) -> str:
        title = title.strip()
        if not title or len(title) > _TITLE_MAX:
            raise ValidationError("title must be 1-300 characters")
        return title

    async def _visible(self, actor: Actor, book_id: uuid.UUID) -> Book:
        family_id = self._family_id(actor)
        await self.access.require(actor, family_id, Perm.CONTENT_MANAGE)
        book = await self.books.get_visible(book_id, family_id)
        if book is None:
            raise NotFoundError("book")
        return book

    async def _owned(self, actor: Actor, book_id: uuid.UUID) -> Book:
        book = await self._visible(actor, book_id)
        if book.family_id != self._family_id(actor):
            raise PermissionDenied("only the owner family may change a book")
        return book

    async def _dto(self, book: Book) -> BookDTO:
        codes = await self.catalog.subject_codes()
        return self._to_dto(book, codes[book.subject_id])

    @staticmethod
    def _to_dto(book: Book, subject_code: str) -> BookDTO:
        return BookDTO(
            id=book.id,
            family_id=book.family_id,
            uploaded_by=book.uploaded_by,
            visibility=book.visibility,
            title=book.title,
            author=book.author,
            subject_code=subject_code,
            grade=book.grade,
            track=book.track,
            language=book.language,
            status=book.status,
            pages_count=book.pages_count,
        )

    async def _remove_files(self, keys: builtins.list[str]) -> None:
        for key in keys:
            try:
                await self.storage.delete(key)
            except Exception:
                logger.exception("cannot delete file {}", key)
