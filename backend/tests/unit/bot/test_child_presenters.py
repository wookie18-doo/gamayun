import uuid
from datetime import date, datetime

from app.bot import texts
from app.bot.callbacks import ReviewCb, SubmitCb, TaskCb, WeekCb
from app.bot.presenters.review import present_review_item
from app.bot.presenters.task import (
    present_collected,
    present_hint,
    present_submit_prompt,
    present_task,
)
from app.bot.presenters.week import pick_keyboard, present_subject, present_week
from app.db.sql.models.enums import (
    ExerciseOrigin,
    ExerciseStatus,
    Grade,
    Language,
    SubmissionKind,
    Track,
    VerdictResult,
    VerdictSource,
)
from app.services.dto.checking import ReviewItemDTO, VerdictDTO
from app.services.dto.child_view import (
    ChildResultDTO,
    ChildWeekDTO,
    HintDTO,
    SubjectProgressDTO,
    TaskItemDTO,
    TaskViewDTO,
)
from app.services.dto.exercise import ExerciseDTO

AID = uuid.uuid4()


def _buttons(markup) -> list:  # noqa: ANN001
    return [button for row in markup.inline_keyboard for button in row]


def _task(**changes) -> TaskViewDTO:  # noqa: ANN003
    values = {
        "assignment_id": AID,
        "week_id": uuid.uuid4(),
        "subject_code": "math",
        "task_type_code": "numeric",
        "kind": SubmissionKind.PHOTO,
        "text": "2 + 2 = ?",
        "image_keys": [],
        "hint_count": 2,
        "state": "todo",
        "carried": False,
    }
    values.update(changes)
    return TaskViewDTO(**values)


def test_callback_data_fits_telegram_limit() -> None:
    """Every callback string is at most 64 bytes."""
    packed = [
        WeekCb(action="subject", subject="retelling").pack(),
        TaskCb(action="hint", id=AID.hex, n=9).pack(),
        TaskCb(action="sub", id=AID.hex).pack(),
        SubmitCb(action="pick", id=AID.hex).pack(),
        ReviewCb(action="done", id=AID.hex).pack(),
    ]
    assert all(len(item.encode()) <= 64 for item in packed)


def test_notification_buttons_match_the_callback_factories() -> None:
    """The strings the notification service sends unpack into the factories."""
    assert WeekCb.unpack("wk:open:") == WeekCb(action="open", subject="")
    assert WeekCb(action="open").pack() == "wk:open:"
    unpacked = ReviewCb.unpack(f"rv:ok:{AID.hex}")
    assert (unpacked.action, unpacked.id) == ("ok", AID.hex)


def test_week_overview_counts_and_subjects() -> None:
    """The overview shows the counter and one button per subject."""
    week = ChildWeekDTO(
        week_id=uuid.uuid4(),
        starts_on=date(2026, 11, 23),
        total=17,
        handed_in=3,
        subjects=[
            SubjectProgressDTO(
                subject_code="math", subject_name="Математика", total=8, handed_in=2
            ),
            SubjectProgressDTO(
                subject_code="drawing", subject_name="Рисование", total=2, handed_in=1
            ),
        ],
    )
    shown = present_week(week)
    assert shown["text"] == "Задания на неделю — сделано 3 из 17"
    buttons = _buttons(shown["reply_markup"])
    assert [item.text for item in buttons] == ["Математика  2/8", "Рисование  1/2"]
    assert WeekCb.unpack(buttons[0].callback_data).subject == "math"
    assert present_week(None) == {"text": texts.WEEK_EMPTY}


def test_subject_list_marks_state_and_carry() -> None:
    """Tasks show their state, carried ones are marked, a back button ends the list."""
    tasks = [
        TaskItemDTO(
            assignment_id=AID, number=1, title="2 + 2", state="todo", carried=False
        ),
        TaskItemDTO(
            assignment_id=uuid.uuid4(),
            number=2,
            title="3 + 3",
            state="checking",
            carried=True,
        ),
    ]
    shown = present_subject("Математика", tasks)
    assert shown["text"] == "Математика: сделано 1 из 2"
    labels = [item.text for item in _buttons(shown["reply_markup"])]
    assert labels[0] == "1. 2 + 2"
    assert "проверяем" in labels[1]
    assert "перенесено" in labels[1]
    assert labels[-1] == texts.BACK_TO_WEEK


def test_task_card_buttons_depend_on_state() -> None:
    """A task to do has a hand-in button and no hint button."""
    todo = [item.text for item in _buttons(present_task(_task())["reply_markup"])]
    assert todo == [texts.SUBMIT_BUTTON, texts.BACK_TO_SUBJECT]
    voice = present_task(_task(kind=SubmissionKind.VOICE, hint_count=0))
    assert texts.SUBMIT_VOICE_BUTTON in [i.text for i in _buttons(voice["reply_markup"])]
    checking = present_task(_task(state="checking"))
    assert texts.TASK_CHECKING in checking["text"]
    assert len(_buttons(checking["reply_markup"])) == 1


def test_task_card_shows_result_and_comment_only_when_decided() -> None:
    """The result and the parent's comment come with a final state."""
    done = present_task(
        _task(state="done", result=ChildResultDTO(done=True, comment="Молодец"))
    )
    assert done["text"].splitlines()[-1] == "Молодец"
    assert texts.TASK_RESULT_DONE in done["text"]
    missed = present_task(_task(state="not_done", result=ChildResultDTO(done=False)))
    assert texts.TASK_RESULT_NOT_DONE in missed["text"]


def test_hint_offers_the_next_one() -> None:
    """A hint with more behind it carries a button for the next index."""
    first = present_hint(AID, HintDTO(index=0, text="Сложи", has_more=True))
    button = _buttons(first["reply_markup"])[0]
    assert TaskCb.unpack(button.callback_data).n == 1
    last = present_hint(AID, HintDTO(index=1, text="Ответ 4", has_more=False))
    assert "reply_markup" not in last


def test_submit_prompts_per_kind() -> None:
    """Photos get collect buttons; a voice task gets only a cancel button."""
    photo = present_submit_prompt(_task(), 0)
    assert texts.SUBMIT_PROMPT == photo["text"]
    assert len(_buttons(photo["reply_markup"])) == 3
    assert present_collected(2)["text"] == texts.SUBMIT_FILES.format(count=2)
    voice = present_submit_prompt(_task(kind=SubmissionKind.VOICE), 0)
    assert voice["text"] == texts.SUBMIT_VOICE_PROMPT
    assert len(_buttons(voice["reply_markup"])) == 1


def test_pick_keyboard_marks_selected_tasks() -> None:
    """Picked tasks get a check mark; the last row finishes picking."""
    other = uuid.uuid4()
    tasks = [
        TaskItemDTO(assignment_id=AID, number=1, title="a", state="todo", carried=False),
        TaskItemDTO(assignment_id=other, number=2, title="b", state="todo", carried=False),
    ]
    buttons = _buttons(pick_keyboard(tasks, {other}))
    assert buttons[0].text == "1. a"
    assert buttons[1].text == "✅ 2. b"
    assert SubmitCb.unpack(buttons[-1].callback_data).action == "back"


def _review_item(ai: VerdictDTO | None) -> ReviewItemDTO:
    exercise = ExerciseDTO(
        id=uuid.uuid4(),
        family_id=None,
        book_id=None,
        book_page_id=None,
        number_in_book=None,
        subject_code="math",
        task_type_code="numeric",
        topic_code=None,
        grade=Grade.G2,
        track=Track.REGULAR,
        level=3,
        language=Language.RU,
        status=ExerciseStatus.APPROVED,
        origin=ExerciseOrigin.BOOK,
        parent_exercise_id=None,
        body={"question": "2 + 2 = ?"},
        answer={"value": "4"},
        solution=None,
        hints=[],
        needs_answer=False,
    )
    return ReviewItemDTO(
        assignment_id=AID,
        week_id=uuid.uuid4(),
        child_id=uuid.uuid4(),
        child_name="Миша",
        subject_code="math",
        task_type_code="numeric",
        exercise=exercise,
        submission_id=None,
        kind=None,
        file_keys=[],
        transcript=None,
        ai=ai,
        needs_attention=False,
        submitted_at=None,
    )


def test_review_item_shows_ai_hint_and_decision_buttons() -> None:
    """The parent sees the answer, the AI verdict and both decisions."""
    ai = VerdictDTO(
        id=uuid.uuid4(),
        assignment_id=AID,
        submission_id=None,
        source=VerdictSource.AI,
        result=VerdictResult.INCORRECT,
        grade=None,
        confidence=0.82,
        is_final=False,
        comment=None,
        details={"error_location": "шаг 2"},
        created_at=datetime(2026, 11, 23),
    )
    shown = present_review_item(_review_item(ai))
    assert "Миша" in shown["text"]
    assert "Ответ эталона: 4" in shown["text"]
    assert "ИИ: неверно (82%); шаг 2" in shown["text"]
    buttons = _buttons(shown["reply_markup"])
    assert ReviewCb.unpack(buttons[0].callback_data).action == "done"
    assert ReviewCb.unpack(buttons[1].callback_data).action == "no"
    assert buttons[2].url.endswith("/review")
    assert texts.REVIEW_AI_NONE in present_review_item(_review_item(None))["text"]



def test_a_task_with_hints_still_has_no_hint_button() -> None:
    """Hints exist in the data, but the bot never offers them."""
    task = _task(hint_count=3)

    buttons = _buttons(present_task(task)["reply_markup"])

    assert "Подсказка" not in [item.text for item in buttons]
    assert TaskCb(action="hint", id=AID.hex).pack() not in [
        item.callback_data for item in buttons
    ]

