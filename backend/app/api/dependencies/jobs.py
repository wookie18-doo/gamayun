"""Dependency provider for the background job dispatcher."""

from starlette.requests import Request

from app.libs.jobs.dispatcher import JobDispatcher


def get_job_dispatcher(request: Request) -> JobDispatcher:
    """
    Return the dispatcher built at startup.

    :param request: current request.
    :return: dispatcher shared across requests.
    """
    return request.app.state.job_dispatcher
