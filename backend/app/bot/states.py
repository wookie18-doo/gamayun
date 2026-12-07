from aiogram.fsm.state import State, StatesGroup


class SubmitFlow(StatesGroup):
    """A child handing in work: collecting photos, or waiting for a voice."""

    collecting = State()
    voice = State()
