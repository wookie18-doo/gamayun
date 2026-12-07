from aiogram.filters.callback_data import CallbackData

WEEK_PREFIX = "wk"
TASK_PREFIX = "tk"
SUBMIT_PREFIX = "sb"
REVIEW_PREFIX = "rv"


class WeekCb(CallbackData, prefix=WEEK_PREFIX):
    """Week overview: open the list, or open one subject."""

    action: str
    subject: str = ""


class TaskCb(CallbackData, prefix=TASK_PREFIX):
    """A task: open its card, ask for a hint or start handing it in."""

    action: str
    id: str
    n: int = 0


class SubmitCb(CallbackData, prefix=SUBMIT_PREFIX):
    """Steps of handing in: add a task, pick one, finish or cancel."""

    action: str
    id: str = ""


class ReviewCb(CallbackData, prefix=REVIEW_PREFIX):
    """Parent actions: confirm the AI for a submission, decide one task."""

    action: str
    id: str
