"""Dependency providing the :class:`~app.services.actor.Actor` of a request."""

from fastapi import Depends

from app.api.base.base import RequestUser
from app.api.dependencies.auth import require_auth
from app.services.actor import Actor


def get_actor(user: RequestUser = Depends(require_auth)) -> Actor:
    """
    Build the API actor from the authenticated user.

    The family always comes from the user, never from the request path.

    :param user: the authenticated, active user proxy.
    :return: actor for services.
    """
    return Actor(user_id=user.id, family_id=user.family_id, via="api")
