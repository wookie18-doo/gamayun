import uuid
from functools import partial

from sqlmodel.ext.asyncio.session import AsyncSession

from app.dal.embedding_query import EmbeddingQuery
from app.dal.exercise_query import ExerciseQuery
from app.dal.subject_query import SubjectQuery
from app.libs.embeddings.protocol import Embedder
from app.libs.jobs.dispatcher import JobDispatcher
from app.libs.language.sentences import build_splitter
from app.services.actor import Actor
from app.services.after_commit import register_after_commit
from app.services.errors import PermissionDenied

SUBJECT = "retelling"
EMBED_JOB = "content.embed_retelling_text"


class RetellingService:
    """Keeps the embeddings of retelling source texts up to date."""

    def __init__(
        self,
        session: AsyncSession,
        embedder: Embedder,
        jobs: JobDispatcher | None = None,
    ) -> None:
        self.session = session
        self.embedder = embedder
        self.jobs = jobs
        self.exercises = ExerciseQuery(session)
        self.embeddings = EmbeddingQuery(session)
        self.catalog = SubjectQuery(session)

    async def embed_exercise(self, actor: Actor, exercise_id: uuid.UUID) -> bool:
        """
        Compute the full-text and per-sentence embeddings of a retelling text.

        Does nothing for exercises of other subjects or without a text.

        :param actor: the system actor.
        :param exercise_id: exercise id.
        :raises PermissionDenied: if the actor is not the system.
        :return: ``True`` if embeddings were stored.
        """
        if not actor.is_system:
            raise PermissionDenied("only the system may embed texts")
        exercise = await self.exercises.get(exercise_id)
        if exercise is None:
            return False
        subjects = await self.catalog.subject_codes()
        text = str(exercise.body.get("text", "")).strip()
        if subjects.get(exercise.subject_id) != SUBJECT or not text:
            return False
        sentences = list(build_splitter(exercise.language.value).split(text)) or [text]
        vectors = await self.embedder.embed([text, *sentences])
        await self.embeddings.replace(
            exercise.id,
            model=self.embedder.model,
            dim=self.embedder.dim,
            full=(text, vectors[0]),
            sentences=list(zip(sentences, vectors[1:], strict=True)),
        )
        return True

    async def reindex(self, actor: Actor) -> int:
        """
        Queue the recomputation of every stale retelling embedding.

        Run it after changing ``EMB_MODEL``/``EMB_DIM`` and the migration that
        resizes the vector column. Until a text is recomputed, checks embed its
        source on the fly.

        :param actor: the system actor.
        :raises PermissionDenied: if the actor is not the system.
        :return: number of exercises queued.
        """
        if not actor.is_system:
            raise PermissionDenied("only the system may reindex")
        subject = await self.catalog.get_subject_by_code(SUBJECT)
        if subject is None or subject.id is None or self.jobs is None:
            return 0
        stale = await self.embeddings.stale_exercises(
            subject.id, self.embedder.model, self.embedder.dim
        )
        for exercise_id in stale:
            register_after_commit(
                self.session, partial(self.jobs.dispatch, EMBED_JOB, str(exercise_id))
            )
        return len(stale)

