import asyncio
import io
import uuid
from datetime import date
from unittest.mock import AsyncMock, MagicMock

import pytest
from aiogram.types import CallbackQuery, Message
from PIL import Image

from app.bot import texts
from app.bot.callbacks import ReviewCb, SubmitCb, TaskCb, WeekCb
from app.bot.routers import onboarding, parent, submit, task, week
from app.bot.states import SubmitFlow
from app.db.sql.models.enums import SubmissionKind, VerdictResult
from app.services.actor import Actor
from app.services.dto.checking import FileRef
from app.services.dto.child_view import (
    ChildWeekDTO,
    HintDTO,
    SubjectProgressDTO,
    TaskItemDTO,
    TaskViewDTO,
)
from app.services.errors import NotFoundError

AID = uuid.uuid4()
ACTOR = Actor(uuid.uuid4(), uuid.uuid4(), "bot")


def _message() -> MagicMock:
    message = MagicMock(spec=Message)
    message.answer = AsyncMock()
    message.edit_text = AsyncMock()
    message.edit_reply_markup = AsyncMock()
    message.answer_photo = AsyncMock()
    return message


def _query(message: MagicMock | None = None) -> MagicMock:
    query = MagicMock(spec=CallbackQuery)
    query.message = message or _message()
    query.answer = AsyncMock()
    return query


def _state(data: dict | None = None) -> AsyncMock:
    state = AsyncMock()
    state.get_data.return_value = data or {}
    return state


def _week() -> ChildWeekDTO:
    return ChildWeekDTO(
        week_id=uuid.uuid4(),
        starts_on=date(2026, 11, 23),
        total=2,
        handed_in=1,
        subjects=[
            SubjectProgressDTO(
                subject_code="math", subject_name="Математика", total=2, handed_in=1
            )
        ],
    )


def _task(kind: SubmissionKind = SubmissionKind.PHOTO) -> TaskViewDTO:
    return TaskViewDTO(
        assignment_id=AID,
        week_id=uuid.uuid4(),
        subject_code="math",
        task_type_code="numeric",
        kind=kind,
        text="2 + 2",
        image_keys=["exercises/a.png"],
        hint_count=1,
        state="todo",
        carried=False,
    )


async def test_role_filters() -> None:
    """Only a child passes the child filter; only owner and parent the parent one."""
    event = MagicMock()
    assert await week.is_child(event, role="child") is True
    assert await week.is_child(event, role="parent") is False
    assert await week.is_child(event) is False
    assert await parent.is_parent(event, role="owner") is True
    assert await parent.is_parent(event, role="parent") is True
    assert await parent.is_parent(event, role="child") is False


async def test_filters_work_when_aiogram_calls_them() -> None:
    """aiogram passes the event first and the data by name; both must bind."""
    from aiogram.dispatcher.event.handler import CallableObject

    event = MagicMock()
    child = CallableObject(week.is_child)
    assert await child.call(event, role="child", other="ignored") is True
    unbound = CallableObject(onboarding.is_unbound)
    assert await unbound.call(event, actor=None) is True


async def test_show_week_answers_with_the_overview() -> None:
    """/start and /week show the overview built from the child's week."""
    child_view = MagicMock()
    child_view.current_week = AsyncMock(return_value=_week())
    message = _message()
    await week.show_week(message, ACTOR, child_view)
    shown = message.answer.await_args.kwargs
    assert shown["text"] == "Задания на неделю — сделано 1 из 2"


async def test_open_subject_lists_tasks_and_needs_a_week() -> None:
    """A subject button edits the message with its tasks."""
    summary = _week()
    child_view = MagicMock()
    child_view.current_week = AsyncMock(return_value=summary)
    child_view.subject_tasks = AsyncMock(
        return_value=[
            TaskItemDTO(
                assignment_id=AID, number=1, title="2 + 2", state="todo", carried=False
            )
        ]
    )
    query = _query()
    await week.open_subject(
        query, WeekCb(action="subject", subject="math"), ACTOR, child_view
    )
    child_view.subject_tasks.assert_awaited_once_with(ACTOR, summary.week_id, "math")
    assert query.message.edit_text.await_args.kwargs["text"].startswith("Математика")
    query.answer.assert_awaited_once()
    child_view.current_week = AsyncMock(return_value=None)
    with pytest.raises(NotFoundError):
        await week.open_subject(
            _query(), WeekCb(action="subject", subject="math"), ACTOR, child_view
        )


async def test_open_task_sends_pictures_once_then_uses_the_cache() -> None:
    """A picture is uploaded once; its Telegram file id is cached in Redis."""
    child_view = MagicMock()
    child_view.task = AsyncMock(return_value=_task())
    media = MagicMock()
    media.read = AsyncMock(return_value=b"png")
    redis = MagicMock()
    redis.get_value = AsyncMock(side_effect=[None, "FILEID"])
    redis.set_value = AsyncMock()
    photo = MagicMock()
    photo.photo = [MagicMock(file_id="small"), MagicMock(file_id="FILEID")]
    first = _query()
    first.message.answer_photo.return_value = photo
    callback = TaskCb(action="open", id=AID.hex)
    await task.open_task(first, callback, ACTOR, child_view, media, redis)
    media.read.assert_awaited_once_with(ACTOR, "exercises/a.png")
    redis.set_value.assert_awaited_once_with("bot:fileid:exercises/a.png", "FILEID")
    assert first.message.answer.await_args.kwargs["text"] == "2 + 2"
    second = _query()
    await task.open_task(second, callback, ACTOR, child_view, media, redis)
    second.message.answer_photo.assert_awaited_once_with("FILEID")
    media.read.assert_awaited_once()


async def test_give_hint_shows_the_requested_hint() -> None:
    """The hint button asks for the hint with the given number."""
    child_view = MagicMock()
    child_view.hint = AsyncMock(
        return_value=HintDTO(index=1, text="Подумай", has_more=False)
    )
    query = _query()
    await task.give_hint(
        query, TaskCb(action="hint", id=AID.hex, n=1), ACTOR, child_view
    )
    child_view.hint.assert_awaited_once_with(ACTOR, AID, 1)
    assert query.message.answer.await_args.kwargs["text"] == "💡 Подумай"


@pytest.mark.parametrize(
    ("kind", "expected"),
    [
        (SubmissionKind.PHOTO, SubmitFlow.collecting),
        (SubmissionKind.VOICE, SubmitFlow.voice),
    ],
)
async def test_start_submit_sets_the_state_by_kind(
    kind: SubmissionKind, expected: object
) -> None:
    """Handing in begins with photos or with a voice message, by task kind."""
    child_view = MagicMock()
    child_view.task = AsyncMock(return_value=_task(kind))
    state = _state()
    await task.start_submit(
        _query(), TaskCb(action="sub", id=AID.hex), state, ACTOR, child_view
    )
    state.clear.assert_awaited_once()
    state.update_data.assert_awaited_once_with(
        assignment_ids=[AID.hex], files=[], kind=kind.value
    )
    state.set_state.assert_awaited_once_with(expected)


async def test_collect_photo_stores_and_counts() -> None:
    """A photo is downloaded, stored and added to the collected files."""
    bot = MagicMock()
    bot.download = AsyncMock(return_value=io.BytesIO(b"jpg"))
    media = MagicMock()
    media.store_submission_file = AsyncMock(
        return_value=FileRef(storage_key="submissions/x.jpg", mime="image/jpeg")
    )
    message = _message()
    message.chat.id = 1
    message.media_group_id = None
    message.photo = [MagicMock(file_id="small"), MagicMock(file_id="big")]
    state = _state({"files": []})
    await submit.collect_photo(message, bot, state, ACTOR, media)
    bot.download.assert_awaited_once_with("big")
    media.store_submission_file.assert_awaited_once_with(ACTOR, b"jpg", "image/jpeg")
    saved = state.update_data.await_args.kwargs["files"]
    assert saved == [{"storage_key": "submissions/x.jpg", "mime": "image/jpeg", "tg_file_unique_id": None}]
    assert message.answer.await_args.kwargs["text"] == texts.SUBMIT_FILES.format(count=1)


async def test_finish_needs_files_then_submits() -> None:
    """«Готово» without files asks for a photo; with files it hands in the work."""
    submissions = MagicMock()
    submissions.submit = AsyncMock()
    empty = _query()
    await submit.finish_submit(
        empty, _state({"assignment_ids": [AID.hex], "kind": "photo", "files": []}), ACTOR, submissions
    )
    empty.answer.assert_awaited_once_with(texts.SUBMIT_NO_FILES, show_alert=True)
    submissions.submit.assert_not_awaited()
    state = _state(
        {
            "assignment_ids": [AID.hex],
            "kind": "photo",
            "files": [{"storage_key": "k", "mime": "image/jpeg"}],
        }
    )
    query = _query()
    await submit.finish_submit(query, state, ACTOR, submissions)
    sent = submissions.submit.await_args.args[1]
    assert sent.assignment_ids == [AID]
    assert sent.kind == SubmissionKind.PHOTO
    assert [item.storage_key for item in sent.files] == ["k"]
    state.clear.assert_awaited_once()
    query.message.answer.assert_awaited_once_with(texts.SUBMIT_SENT)


async def test_voice_is_submitted_at_once() -> None:
    """A voice retelling is stored and handed in without a finish step."""
    bot = MagicMock()
    bot.download = AsyncMock(return_value=io.BytesIO(b"ogg"))
    media = MagicMock()
    ref = FileRef(storage_key="v.ogg", mime="audio/ogg")
    media.store_submission_file = AsyncMock(return_value=ref)
    submissions = MagicMock()
    submissions.submit = AsyncMock()
    message = _message()
    message.voice = MagicMock(file_id="v1", mime_type=None)
    state = _state({"assignment_ids": [AID.hex], "kind": "voice"})
    await submit.collect_voice(message, bot, state, ACTOR, media, submissions)
    media.store_submission_file.assert_awaited_once_with(ACTOR, b"ogg", "audio/ogg")
    assert submissions.submit.await_args.args[1].kind == SubmissionKind.VOICE
    message.answer.assert_awaited_once_with(texts.SUBMIT_SENT)


async def test_pick_toggles_but_keeps_one_task() -> None:
    """Picking adds or removes a task; the last picked one cannot be removed."""
    other = uuid.uuid4()
    child_view = MagicMock()
    child_view.open_tasks = AsyncMock(return_value=[])
    state = _state({"assignment_ids": [AID.hex]})
    await submit.pick_task(
        _query(), SubmitCb(action="pick", id=other.hex), state, ACTOR, child_view
    )
    state.update_data.assert_awaited_once_with(assignment_ids=[AID.hex, other.hex])
    state = _state({"assignment_ids": [AID.hex]})
    await submit.pick_task(
        _query(), SubmitCb(action="pick", id=AID.hex), state, ACTOR, child_view
    )
    state.update_data.assert_awaited_once_with(assignment_ids=[AID.hex])


async def test_cancel_clears_the_flow() -> None:
    """Cancel clears the state and says so."""
    state = _state()
    query = _query()
    await submit.cancel_submit(query, state)
    state.clear.assert_awaited_once()
    query.message.answer.assert_awaited_once_with(texts.SUBMIT_CANCELLED)


async def test_parent_confirms_and_decides() -> None:
    """Parent buttons call the review service with the right ids and results."""
    reviews = MagicMock()
    reviews.confirm_submission = AsyncMock(return_value=[object()])
    reviews.set_result = AsyncMock()
    query = _query()
    await parent.confirm_submission(
        query, ReviewCb(action="ok", id=AID.hex), ACTOR, reviews
    )
    reviews.confirm_submission.assert_awaited_once_with(ACTOR, AID)
    query.answer.assert_awaited_once_with(texts.REVIEW_CONFIRMED, show_alert=True)
    await parent.decide_task(
        _query(), ReviewCb(action="no", id=AID.hex), ACTOR, reviews
    )
    data = reviews.set_result.await_args.args
    assert data[1] == AID
    assert data[2].result == VerdictResult.NOT_DONE
    reviews.confirm_submission.return_value = []
    empty = _query()
    await parent.confirm_submission(
        empty, ReviewCb(action="ok", id=AID.hex), ACTOR, reviews
    )
    empty.answer.assert_awaited_once_with(
        texts.REVIEW_NOTHING_TO_CONFIRM, show_alert=True
    )


async def test_review_queue_is_empty_or_listed() -> None:
    """/review answers that nothing waits, or shows the items."""
    reviews = MagicMock()
    reviews.queue = AsyncMock(return_value=[])
    message = _message()
    await parent.show_queue(message, ACTOR, reviews, MagicMock())
    message.answer.assert_awaited_once_with(texts.REVIEW_EMPTY)


class _Store:
    """A tiny FSM context keeping its data in a dict."""

    def __init__(self) -> None:
        self.data: dict = {"files": []}

    async def get_data(self) -> dict:
        return dict(self.data)

    async def update_data(self, **values: object) -> None:
        self.data.update(values)


async def test_album_photos_are_all_kept_and_answered_once() -> None:
    """Concurrent album photos all land in the list; only the first answers."""
    bot = MagicMock()
    bot.download = AsyncMock(side_effect=lambda file_id: io.BytesIO(file_id.encode()))
    counter = iter(range(10))
    media = MagicMock()
    media.store_submission_file = AsyncMock(
        side_effect=lambda actor, content, mime: FileRef(
            storage_key=f"k{next(counter)}", mime=mime
        )
    )
    store = _Store()
    messages = []
    for index in range(3):
        message = _message()
        message.chat.id = 7
        message.media_group_id = "album-1"
        message.photo = [MagicMock(file_id=f"p{index}")]
        messages.append(message)
    await asyncio.gather(
        *(submit.collect_photo(m, bot, store, ACTOR, media) for m in messages)  # type: ignore[arg-type]
    )
    assert len(store.data["files"]) == 3
    assert sorted(item["storage_key"] for item in store.data["files"]) == ["k0", "k1", "k2"]
    assert sum(m.answer.await_count for m in messages) == 1
    lone = _message()
    lone.chat.id = 7
    lone.media_group_id = None
    lone.photo = [MagicMock(file_id="solo")]
    await submit.collect_photo(lone, bot, store, ACTOR, media)  # type: ignore[arg-type]
    assert len(store.data["files"]) == 4
    lone.answer.assert_awaited_once()


async def test_open_task_shrinks_a_picture_telegram_would_refuse() -> None:
    """Telegram takes no photo whose width plus height exceeds 10000."""
    buffer = io.BytesIO()
    Image.new("RGB", (8000, 6000), "white").save(buffer, format="JPEG")
    child_view = MagicMock()
    child_view.task = AsyncMock(return_value=_task())
    media = MagicMock()
    media.read = AsyncMock(return_value=buffer.getvalue())
    redis = MagicMock()
    redis.get_value = AsyncMock(return_value=None)
    redis.set_value = AsyncMock()
    query = _query()
    await task.open_task(
        query, TaskCb(action="open", id=AID.hex), ACTOR, child_view, media, redis
    )
    sent = query.message.answer_photo.await_args.args[0]
    with Image.open(io.BytesIO(sent.data)) as image:
        assert sum(image.size) <= 10000
