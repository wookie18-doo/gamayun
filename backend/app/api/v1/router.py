from fastapi.routing import APIRouter

from app.api.v1 import (
    auth,
    books,
    children,
    drawings,
    exercises,
    family,
    files,
    invites,
    me,
    monitoring,
    plan,
    progress,
    review,
    subjects,
    submissions,
    users,
    weeks,
)

v1_router = APIRouter()
v1_router.include_router(monitoring.router)
v1_router.include_router(users.router)
v1_router.include_router(auth.router)
v1_router.include_router(me.router)
v1_router.include_router(family.router)
v1_router.include_router(children.router)
v1_router.include_router(invites.router)
v1_router.include_router(subjects.router)
v1_router.include_router(books.router)
v1_router.include_router(exercises.router)
v1_router.include_router(files.router)
v1_router.include_router(plan.router)
v1_router.include_router(weeks.router)
v1_router.include_router(review.router)
v1_router.include_router(submissions.router)
v1_router.include_router(drawings.router)
v1_router.include_router(progress.router)
