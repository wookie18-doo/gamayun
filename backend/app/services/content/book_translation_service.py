import uuid
from pathlib import PurePosixPath

from loguru import logger
from sqlmodel.ext.asyncio.session import AsyncSession

from app.config.settings import settings
from app.dal.book_query import BookQuery
from app.dal.exercise_query import ExerciseQuery, ExerciseSelection
from app.dal.subject_query import SubjectQuery
from app.db.sql.models.book import Book
from app.db.sql.models.enums import (
    BookStatus,
    BookVisibility,
    ExerciseOrigin,
    ExerciseStatus,
    Language,
)
from app.libs.storage.protocol import Storage
from app.services.access_service import AccessService
from app.services.actor import Actor
from app.services.content.translation_service import TranslationService
from app.services.dto.book import BookDTO
from app.services.errors import NotFoundError, ValidationError
from app.services.permissions import Perm

_PAGE = 500
_TITLE_ROOM = 290


class BookTranslationService:
    """
    Translates a whole book: its scans, the page texts and every task.

    The result is a new book of the family, linked to the source by
    ``translation_of_id``. Its tasks are candidates until a parent approves
    them; tasks of types that cannot be translated are left out.
    """

    def __init__(
        self,
        session: AsyncSession,
        translation: TranslationService,
        storage: Storage,
    ) -> None:
        self.session = session
        self.translation = translation
        self.storage = storage
        self.books = BookQuery(session)
        self.exercises = ExerciseQuery(session)
        self.catalog = SubjectQuery(session)
        self.access = AccessService(session)

    async def translate_book(
        self,
        actor: Actor,
        book_id: uuid.UUID,
        language: str,
        *,
        family_id: uuid.UUID | None = None,
    ) -> BookDTO:
        """
        Translate a book into a language, or return the translation that exists.

        :param actor: parent of a family, or the system actor with ``family_id``.
        :param book_id: book to translate; the family must be able to see it.
        :param language: target language code.
        :param family_id: owner of the translation for the system actor.
        :raises NotFoundError: if the book is not visible to the family.
        :raises ValidationError: if the language is unsupported or the same.
        :raises ServiceUnavailableError: if the translator fails.
        :return: the translated book.
        """
        owner = await self._owner(actor, family_id)
        source = await self.books.get_visible(book_id, owner)
        if source is None:
            raise NotFoundError("book")
        target = self._language(source.language, language)
        if source.status != BookStatus.READY:
            raise ValidationError("only a ready book can be translated")
        existing = await self.books.find_translation(source.id, target, owner)
        subject_code = (await self.catalog.subject_codes())[source.subject_id]
        if existing is not None:
            return _dto(existing, subject_code)
        book = await self.books.create(
            family_id=owner,
            uploaded_by=actor.user_id,
            visibility=BookVisibility.FAMILY,
            title=f"{source.title[:_TITLE_ROOM]} [{target.value}]",
            author=source.author,
            subject_id=source.subject_id,
            grade=source.grade,
            track=source.track,
            language=target,
            file_key=source.file_key,
            status=BookStatus.IMPORTING,
            pages_count=source.pages_count,
            translation_of_id=source.id,
        )
        book.file_key = await self._copy(
            source.file_key, f"books/{owner}/{book.id}/source{_suffix(source.file_key)}"
        )
        page_map = await self._pages(source.id, book.id, owner, source.language, target)
        await self._exercises(
            actor, source.id, book.id, owner, target, page_map, source.language
        )
        await self.session.flush()
        await self.books.settle_ready(book)
        return _dto(book, subject_code)

    async def _pages(
        self,
        source_id: uuid.UUID,
        book_id: uuid.UUID,
        family_id: uuid.UUID,
        source_lang: Language,
        target_lang: Language,
    ) -> dict[uuid.UUID, uuid.UUID]:
        pages = await self.books.pages.list_by_book(source_id)
        texts = [page.text or "" for page in pages]
        translated = await self.translation.translate_texts(
            [text for text in texts if text.strip()], source_lang, target_lang
        )
        iterator = iter(translated)
        mapping: dict[uuid.UUID, uuid.UUID] = {}
        for page, text in zip(pages, texts, strict=True):
            created = await self.books.pages.create(
                book_id=book_id,
                page_no=page.page_no,
                kind=page.kind,
                image_key=await self._copy(
                    page.image_key,
                    f"books/{family_id}/{book_id}/pages/{page.page_no}"
                    f"{_suffix(page.image_key)}",
                ),
                text=next(iterator) if text.strip() else page.text,
            )
            mapping[page.id] = created.id
        return mapping

    async def _exercises(
        self,
        actor: Actor,
        source_id: uuid.UUID,
        book_id: uuid.UUID,
        family_id: uuid.UUID,
        target: Language,
        page_map: dict[uuid.UUID, uuid.UUID],
        source_language: Language,
    ) -> None:
        ids: list[uuid.UUID] = []
        offset = 0
        while True:
            rows = await self.exercises.list_visible(
                family_id,
                ExerciseSelection(book_id=source_id, language=source_language),
                limit=_PAGE,
                offset=offset,
            )
            ids.extend(
                row.id
                for row in rows
                if row.status != ExerciseStatus.REJECTED
                and row.origin != ExerciseOrigin.TRANSLATED
            )
            if len(rows) < _PAGE:
                break
            offset += _PAGE
        for exercise_id in ids:
            await self._one(actor, exercise_id, book_id, family_id, target, page_map)

    async def _one(
        self,
        actor: Actor,
        exercise_id: uuid.UUID,
        book_id: uuid.UUID,
        family_id: uuid.UUID,
        target: Language,
        page_map: dict[uuid.UUID, uuid.UUID],
    ) -> None:
        try:
            async with self.session.begin_nested():
                dto = await self.translation.translate_exercise(
                    actor, exercise_id, target.value, family_id=family_id
                )
                copy = await self.exercises.get(dto.id)
                if copy is None:
                    return
                copy.book_id = book_id
                copy.book_page_id = page_map.get(dto.book_page_id) if dto.book_page_id else None
                await self.session.flush()
        except ValidationError as exc:
            logger.info("exercise {} not translated: {}", exercise_id, exc.message)

    async def _copy(self, key: str, new_key: str) -> str:
        await self.storage.put(new_key, await self.storage.get(key), _mime(key))
        return new_key

    def _language(self, source: Language, language: str) -> Language:
        if language not in settings.supported_languages:
            raise ValidationError(f"language {language} is not supported")
        target = Language(language)
        if target == source:
            raise ValidationError("the book is already in this language")
        return target

    async def _owner(self, actor: Actor, family_id: uuid.UUID | None) -> uuid.UUID:
        if actor.is_system:
            if family_id is None:
                raise NotFoundError("family")
            return family_id
        if actor.family_id is None:
            raise NotFoundError("family")
        await self.access.require(actor, actor.family_id, Perm.CONTENT_MANAGE)
        return actor.family_id


def _suffix(key: str) -> str:
    return PurePosixPath(key).suffix


def _mime(key: str) -> str:
    return {
        ".pdf": "application/pdf",
        ".png": "image/png",
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
    }.get(_suffix(key).lower(), "application/octet-stream")


def _dto(book: Book, subject_code: str) -> BookDTO:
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
