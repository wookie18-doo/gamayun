import uuid
from datetime import UTC, datetime, timedelta

from httpx import AsyncClient
from sqlmodel.ext.asyncio.session import AsyncSession
from starlette import status

from app.db.sql.models.enums import AssignmentStatus, Grade
from app.db.sql.models.week import Assignment
from app.services.actor import Actor
from app.services.checking.submission_service import SubmissionService
from tests.fakes import FakeJobDispatcher, FakeLLM, FakeStorage
from tests.integration.api_helpers import API, bearer
from tests.integration.checking_helpers import (
    PHOTO_FILE,
    check_service,
    child_with_week,
    submit_input,
    vision,
)
from tests.integration.family_factories import actor_for, make_family
from tests.integration.planning_helpers import (
    add_math_exercises,
    make_child_family,
)

PLAN = {
    "weekly_total": 3,
    "subjects": [
        {
            "subject_code": "math",
            "percent": 100,
            "task_types": [{"task_type_code": "numeric", "percent": 100}],
        }
    ],
}
MONDAY = "2026-11-30"


async def _ready(session: AsyncSession):  # noqa: ANN202
    fam = await make_child_family(session)
    await add_math_exercises(session, fam, 8)
    await add_math_exercises(session, fam, 8, grade=Grade.G2)
    return fam


async def test_plan_round_trip(client: AsyncClient, dbsession: AsyncSession, content_env) -> None:  # noqa: ANN001
    """A parent sets the plan and reads it back with per-cell counts."""
    fam = await make_child_family(dbsession)
    headers = bearer(fam.parent)
    put = await client.put(f"{API}/children/{fam.child.id}/plan", json=PLAN, headers=headers)
    assert put.status_code == status.HTTP_200_OK
    got = await client.get(f"{API}/children/{fam.child.id}/plan", headers=headers)
    assert got.json() == put.json()
    assert got.json()["weekly_total"] == 3
    assert sum(cell["quota"] for cell in got.json()["cells"]) == 3
    bad = await client.put(
        f"{API}/children/{fam.child.id}/plan",
        json={**PLAN, "subjects": [{"subject_code": "math", "percent": 60}]},
        headers=headers,
    )
    assert bad.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT


async def test_week_lifecycle_over_http(
    client: AsyncClient,
    dbsession: AsyncSession,
    content_env,  # noqa: ANN001
    job_dispatcher: FakeJobDispatcher,
) -> None:
    """Draft, edit, schedule, approve: the whole parent flow through the API."""
    fam = await _ready(dbsession)
    fam.child.telegram_id = 5001
    await dbsession.flush()
    headers = bearer(fam.parent)
    await client.put(f"{API}/children/{fam.child.id}/plan", json=PLAN, headers=headers)

    created = await client.post(
        f"{API}/children/{fam.child.id}/weeks", json={"starts_on": MONDAY}, headers=headers
    )
    assert created.status_code == status.HTTP_201_CREATED
    week = created.json()
    assert week["status"] == "draft"
    assert len(week["assignments"]) == 3
    assert week["assignments"][0]["exercise"]["subject_code"] == "math"
    again = await client.post(
        f"{API}/children/{fam.child.id}/weeks", json={"starts_on": MONDAY}, headers=headers
    )
    assert again.json()["id"] == week["id"]

    first = week["assignments"][0]
    locked = await client.patch(
        f"{API}/assignments/{first['id']}", json={"locked": True}, headers=headers
    )
    assert locked.json()["locked"] is True
    edited = await client.patch(
        f"{API}/assignments/{first['id']}",
        json={"exercise": {"hints": ["подумай"]}},
        headers=headers,
    )
    assert edited.json()["exercise"]["hints"] == ["подумай"]
    assert edited.json()["exercise"]["origin"] == "edited"

    swapped = await client.post(
        f"{API}/assignments/{week['assignments'][1]['id']}/regenerate",
        json={"level_delta": 1},
        headers=headers,
    )
    assert swapped.status_code == status.HTTP_200_OK
    removed = await client.delete(
        f"{API}/assignments/{week['assignments'][2]['id']}", headers=headers
    )
    assert removed.status_code == status.HTTP_204_NO_CONTENT
    rebuilt = await client.post(f"{API}/weeks/{week['id']}/regenerate", headers=headers)
    assert len(rebuilt.json()["assignments"]) == 3
    assert any(item["locked"] for item in rebuilt.json()["assignments"])

    soon = (datetime.now(UTC) + timedelta(days=2)).isoformat()
    scheduled = await client.post(
        f"{API}/weeks/{week['id']}/approve", json={"send_at": soon}, headers=headers
    )
    assert scheduled.json()["status"] == "scheduled"
    later = (datetime.now(UTC) + timedelta(days=3)).isoformat()
    moved = await client.post(
        f"{API}/weeks/{week['id']}/reschedule", json={"send_at": later}, headers=headers
    )
    assert moved.json()["send_at"].startswith(later[:13])
    back = await client.post(f"{API}/weeks/{week['id']}/unschedule", headers=headers)
    assert back.json()["status"] == "draft"
    sent = await client.post(f"{API}/weeks/{week['id']}/approve", json={}, headers=headers)
    assert sent.json()["status"] == "sent"
    assert all(item["status"] == "issued" for item in sent.json()["assignments"])
    assert any(call[0] == "notify.send" and call[1][0] == 5001 for call in job_dispatcher.calls)

    listing = await client.get(
        f"{API}/children/{fam.child.id}/weeks", params={"from": MONDAY}, headers=headers
    )
    assert [item["id"] for item in listing.json()] == [week["id"]]
    assert listing.json()[0]["total"] == 3

    conflict = await client.post(f"{API}/weeks/{week['id']}/approve", json={}, headers=headers)
    assert conflict.status_code == status.HTTP_409_CONFLICT


async def test_add_assignment_endpoint(client: AsyncClient, dbsession: AsyncSession, content_env) -> None:  # noqa: ANN001
    """A parent adds an exercise of the base to a draft."""
    fam = await _ready(dbsession)
    extra = (await add_math_exercises(dbsession, fam, 1))[0]
    headers = bearer(fam.parent)
    await client.put(f"{API}/children/{fam.child.id}/plan", json=PLAN, headers=headers)
    week = (
        await client.post(
            f"{API}/children/{fam.child.id}/weeks", json={"starts_on": MONDAY}, headers=headers
        )
    ).json()
    added = await client.post(
        f"{API}/weeks/{week['id']}/assignments",
        json={"exercise_id": str(extra.id)},
        headers=headers,
    )
    assert added.status_code == status.HTTP_201_CREATED
    assert added.json()["exercise"]["id"] == str(extra.id)
    duplicate = await client.post(
        f"{API}/weeks/{week['id']}/assignments",
        json={"exercise_id": str(extra.id)},
        headers=headers,
    )
    assert duplicate.status_code == status.HTTP_409_CONFLICT


async def test_review_flow_over_http(
    client: AsyncClient, dbsession: AsyncSession, content_env  # noqa: ANN001
) -> None:
    """The queue lists the work with AI hints; the parent confirms or decides."""
    fam, assignments = await child_with_week(dbsession, [("math", "numeric")] * 2)
    submission = await SubmissionService(dbsession, FakeJobDispatcher()).submit(
        actor_for(fam.child), submit_input(*assignments)
    )
    llm = FakeLLM()
    llm.queue(
        "check.submission",
        vision((assignments[0].id, True, "4", 0.95), (assignments[1].id, True, "9", 0.9)),
    )
    storage = FakeStorage()
    await storage.put(PHOTO_FILE.storage_key, b"jpg", "image/jpeg")
    await check_service(dbsession, llm, storage).run(Actor.system(), submission.id)
    headers = bearer(fam.parent)

    queue = await client.get(f"{API}/review-queue", headers=headers)
    items = queue.json()
    assert [item["assignment_id"] for item in items][0] == str(assignments[1].id)
    assert items[0]["ai"]["result"] == "incorrect"
    assert items[0]["needs_attention"] is True
    assert len(items[0]["file_urls"]) == 1

    shown = await client.get(f"{API}/submissions/{submission.id}", headers=headers)
    assert shown.json()["assignment_ids"]
    assert len(shown.json()["file_urls"]) == 1

    decided = await client.post(
        f"{API}/assignments/{assignments[1].id}/result",
        json={"result": "done", "comment": "ответ верный, ошибка в записи"},
        headers=headers,
    )
    assert decided.json()["status"] == "done"
    confirmed = await client.post(
        f"{API}/review/confirm-ai", json={"ids": [str(assignments[0].id)]}, headers=headers
    )
    assert confirmed.json()[0]["status"] == "done"
    assert (await client.get(f"{API}/review-queue", headers=headers)).json() == []


async def test_access_rules(client: AsyncClient, dbsession: AsyncSession, content_env) -> None:  # noqa: ANN001
    """Anonymous calls get 401, children 403, other families 404."""
    fam = await _ready(dbsession)
    other = await make_family(dbsession)
    parent = bearer(fam.parent)
    await client.put(f"{API}/children/{fam.child.id}/plan", json=PLAN, headers=parent)
    week = (
        await client.post(
            f"{API}/children/{fam.child.id}/weeks", json={"starts_on": MONDAY}, headers=parent
        )
    ).json()
    assert (await client.get(f"{API}/weeks/{week['id']}")).status_code == status.HTTP_401_UNAUTHORIZED
    assert (
        await client.get(f"{API}/weeks/{week['id']}", headers=bearer(fam.child))
    ).status_code == status.HTTP_403_FORBIDDEN
    assert (
        await client.get(f"{API}/weeks/{week['id']}", headers=bearer(other.parent))
    ).status_code == status.HTTP_404_NOT_FOUND
    assert (
        await client.get(f"{API}/children/{fam.child.id}/plan", headers=bearer(other.parent))
    ).status_code == status.HTTP_404_NOT_FOUND
    assert (
        await client.get(f"{API}/review-queue", headers=bearer(fam.child))
    ).status_code == status.HTTP_403_FORBIDDEN


async def test_regenerate_accepts_codes_and_rejects_unknown(
    client: AsyncClient, dbsession: AsyncSession, content_env  # noqa: ANN001
) -> None:
    """The wish takes codes; an unknown code is 422."""
    fam = await _ready(dbsession)
    headers = bearer(fam.parent)
    await client.put(f"{API}/children/{fam.child.id}/plan", json=PLAN, headers=headers)
    week = (
        await client.post(
            f"{API}/children/{fam.child.id}/weeks", json={"starts_on": MONDAY}, headers=headers
        )
    ).json()
    url = f"{API}/assignments/{week['assignments'][0]['id']}/regenerate"

    bad = await client.post(url, json={"task_type_code": "nope"}, headers=headers)
    bad_topic = await client.post(url, json={"topic_code": "nope"}, headers=headers)
    ok = await client.post(url, json={"task_type_code": "numeric"}, headers=headers)

    assert bad.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT
    assert bad_topic.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT
    assert ok.status_code == status.HTTP_200_OK
    assert ok.json()["task_type_code"] == "numeric"


async def test_week_summaries_count_carried_and_not_done(
    client: AsyncClient, dbsession: AsyncSession, content_env  # noqa: ANN001
) -> None:
    """GET /children/{id}/weeks reports done, carried and not_done counts."""
    fam = await _ready(dbsession)
    headers = bearer(fam.parent)
    await client.put(f"{API}/children/{fam.child.id}/plan", json=PLAN, headers=headers)
    week = (
        await client.post(
            f"{API}/children/{fam.child.id}/weeks", json={"starts_on": MONDAY}, headers=headers
        )
    ).json()
    states = [
        AssignmentStatus.DONE,
        AssignmentStatus.CARRIED_OVER,
        AssignmentStatus.NOT_DONE,
    ]
    for item, state in zip(week["assignments"], states, strict=True):
        row = await dbsession.get(Assignment, uuid.UUID(item["id"]))
        assert row is not None
        row.status = state
    await dbsession.flush()

    listing = await client.get(f"{API}/children/{fam.child.id}/weeks", headers=headers)

    summary = listing.json()[0]
    assert (summary["total"], summary["done"]) == (3, 1)
    assert (summary["carried"], summary["not_done"]) == (1, 1)
