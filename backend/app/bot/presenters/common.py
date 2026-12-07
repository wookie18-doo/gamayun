from typing import Any

from app.bot import texts
from app.services.dto.user import UserDTO


def present_text(text: str) -> dict[str, Any]:
    """
    Present a plain text answer.

    :param text: message text.
    :return: keyword arguments for ``message.answer``.
    """
    return {"text": text}


def present_bound(user: UserDTO, *, linked: bool = False) -> dict[str, Any]:
    """
    Present the greeting after a Telegram account was bound.

    :param user: the user the account is bound to.
    :param linked: True when bound through a panel link, not an invite.
    :return: keyword arguments for ``message.answer``.
    """
    template = texts.LINKED if linked else texts.WELCOME
    role = texts.ROLE_NAMES.get(user.role, user.role)
    return {"text": template.format(name=user.first_name, role=role)}
