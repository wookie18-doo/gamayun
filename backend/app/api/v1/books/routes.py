import uuid

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    Path,
    Query,
    Response,
    UploadFile,
    status,
)

from app.api.base.uploads import UploadLimitRoute, read_limited
from app.api.dependencies.actor import get_actor
from app.api.dependencies.content import get_book_service, get_file_links
from app.api.v1.books.schema import (
    BookPageRead,
    BookRead,
    BookUpdate,
    TranslationRequest,
    to_page_read,
)
from app.config.settings import settings
from app.db.sql.models.enums import Grade, Language, Track
from app.services.actor import Actor
from app.services.content.book_service import BookService
from app.services.dto.book import BookChanges, BookDTO, BookScope
from app.services.file_links import FileLinks

router = APIRouter(route_class=UploadLimitRoute)

_MB = 1024 * 1024
_MAX_PAGE = 200


@router.post(
    "/books",
    response_model=BookRead,
    status_code=status.HTTP_201_CREATED,
    tags=["books"],
)
async def upload_book(
    file: UploadFile = File(...),
    title: str = Form(...),
    subject: str = Form(...),
    grade: Grade = Form(...),
    track: Track = Form(...),
    language: Language = Form(...),
    author: str | None = Form(default=None),
    actor: Actor = Depends(get_actor),
    service: BookService = Depends(get_book_service),
) -> BookDTO:
    """
    Upload a book; its import runs in the background after commit.

    :param file: PDF, PNG or JPEG, at most ``MAX_UPLOAD_MB`` megabytes.
    :param title: book title.
    :param subject: subject code.
    :param grade: grade of the book.
    :param track: regular or olympiad.
    :param language: language of the book.
    :param author: optional author.
    :param actor: who is asking.
    :param service: book service.
    :return: the new book.
    """
    data = await read_limited(file, settings.max_upload_mb * _MB)
    return await service.upload(
        actor,
        data,
        file.filename or "upload",
        title=title,
        subject_code=subject,
        grade=grade,
        track=track,
        language=language,
        author=author,
    )


@router.get("/books", response_model=list[BookRead], tags=["books"])
async def list_books(
    grade: Grade | None = None,
    track: Track | None = None,
    language: Language | None = None,
    scope: BookScope = BookScope.ALL,
    limit: int = Query(default=100, ge=1, le=_MAX_PAGE),
    offset: int = Query(default=0, ge=0),
    actor: Actor = Depends(get_actor),
    service: BookService = Depends(get_book_service),
) -> list[BookDTO]:
    """
    List books visible to the current family.

    :param grade: keep only this grade.
    :param track: keep only this track.
    :param language: keep only this language.
    :param scope: own family's books, public books or both.
    :param limit: page size.
    :param offset: rows to skip.
    :param actor: who is asking.
    :param service: book service.
    :return: books, newest first.
    """
    return await service.list(
        actor,
        scope,
        grade=grade,
        track=track,
        language=language,
        limit=limit,
        offset=offset,
    )


@router.get("/books/{book_id}", response_model=BookRead, tags=["books"])
async def get_book(
    book_id: uuid.UUID,
    actor: Actor = Depends(get_actor),
    service: BookService = Depends(get_book_service),
) -> BookDTO:
    """
    Read a book.

    :param book_id: book id.
    :param actor: who is asking.
    :param service: book service.
    :return: the book.
    """
    return await service.get(actor, book_id)


@router.get(
    "/books/{book_id}/pages/{page_no}", response_model=BookPageRead, tags=["books"]
)
async def get_book_page(
    book_id: uuid.UUID,
    page_no: int = Path(ge=1),
    actor: Actor = Depends(get_actor),
    service: BookService = Depends(get_book_service),
    links: FileLinks = Depends(get_file_links),
) -> BookPageRead:
    """
    Read one page with the exercises extracted from it.

    :param book_id: book id.
    :param page_no: 1-based page number.
    :param actor: who is asking.
    :param service: book service.
    :param links: link builder.
    :return: the page.
    """
    return await to_page_read(await service.get_page(actor, book_id, page_no), links)


@router.patch("/books/{book_id}", response_model=BookRead, tags=["books"])
async def update_book(
    book_id: uuid.UUID,
    payload: BookUpdate,
    actor: Actor = Depends(get_actor),
    service: BookService = Depends(get_book_service),
) -> BookDTO:
    """
    Change a book's visibility and metadata.

    :param book_id: book to change.
    :param payload: fields to change.
    :param actor: who is asking.
    :param service: book service.
    :return: the updated book.
    """
    changes = BookChanges(**payload.model_dump(exclude_unset=True))
    return await service.patch(actor, book_id, changes)


@router.delete(
    "/books/{book_id}", status_code=status.HTTP_204_NO_CONTENT, tags=["books"]
)
async def delete_book(
    book_id: uuid.UUID,
    actor: Actor = Depends(get_actor),
    service: BookService = Depends(get_book_service),
) -> Response:
    """
    Delete a book of the current family.

    :param book_id: book to delete.
    :param actor: who is asking.
    :param service: book service.
    :return: an empty response.
    """
    await service.delete(actor, book_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/books/{book_id}/translations",
    status_code=status.HTTP_202_ACCEPTED,
    response_class=Response,
    tags=["books"],
)
async def translate_book(
    book_id: uuid.UUID,
    payload: TranslationRequest,
    actor: Actor = Depends(get_actor),
    service: BookService = Depends(get_book_service),
) -> Response:
    """
    Queue the translation of a whole book into another language.

    :param book_id: book to translate.
    :param payload: target language code.
    :param actor: who is asking.
    :param service: book service.
    :return: an empty 202 response; the translated book appears when done.
    """
    await service.request_translation(actor, book_id, payload.language)
    return Response(status_code=status.HTTP_202_ACCEPTED)

