"""Registry of subject modules and its consistency check against the DB."""

from collections.abc import Sequence
from dataclasses import dataclass

from app.libs.embeddings.protocol import Embedder
from app.libs.llm.protocol import LLMClient
from app.services.language.lexicons import LexiconRegistry
from app.services.retelling.store import EmbeddingStore
from app.services.subjects.base import SubjectModule
from app.services.subjects.copybook import CopybookModule
from app.services.subjects.drawing import DrawingModule
from app.services.subjects.math import MathModule
from app.services.subjects.retelling import RetellingModule
from app.services.subjects.spelling import SpellingModule


@dataclass(frozen=True)
class SubjectDeps:
    """Collaborators subject modules are built from."""

    llm: LLMClient
    embedder: Embedder | None = None
    lexicons: LexiconRegistry | None = None
    embeddings: EmbeddingStore | None = None


class SubjectRegistry:
    """Subject modules by subject code."""

    def __init__(self) -> None:
        self._modules: dict[str, SubjectModule] = {}

    def register(self, module: SubjectModule) -> None:
        """
        Register a module.

        :param module: module to add.
        :raises ValueError: if the subject code is already registered.
        """
        if module.code in self._modules:
            raise ValueError(f"subject {module.code!r} is already registered")
        self._modules[module.code] = module

    def get(self, subject_code: str) -> SubjectModule:
        """
        Find the module of a subject.

        :param subject_code: subject code.
        :raises KeyError: if no module is registered for it.
        :return: the module.
        """
        try:
            return self._modules[subject_code]
        except KeyError:
            raise KeyError(f"no module for subject {subject_code!r}") from None

    def handler(self, subject_code: str, task_type_code: str) -> SubjectModule:
        """
        Find the module handling a task type.

        :param subject_code: subject code.
        :param task_type_code: task type code.
        :raises KeyError: if the subject or the task type has no handler.
        :return: the module.
        """
        module = self.get(subject_code)
        if task_type_code not in module.kinds:
            raise KeyError(f"no handler for {subject_code}/{task_type_code}")
        return module

    def validate_against_db(self, rows: Sequence[tuple[str, str]]) -> None:
        """
        Check that every enabled task type has a handler.

        :param rows: enabled ``(subject_code, task_type_code)`` pairs.
        :raises RuntimeError: listing every pair without a handler.
        """
        missing = [
            f"{subject}/{task_type}"
            for subject, task_type in rows
            if subject not in self._modules
            or task_type not in self._modules[subject].kinds
        ]
        if missing:
            raise RuntimeError(
                "no subject handler for task types: " + ", ".join(missing)
            )

    def codes(self) -> set[str]:
        """
        List the subjects that have a module.

        :return: registered subject codes.
        """
        return set(self._modules)


def build_default_registry(deps: SubjectDeps) -> SubjectRegistry:
    """
    Build the registry with all implemented subject modules.

    :param deps: collaborators for the modules.
    :return: registry with every subject module registered.
    """
    registry = SubjectRegistry()
    registry.register(MathModule(llm=deps.llm))
    registry.register(SpellingModule(llm=deps.llm, lexicons=deps.lexicons))
    registry.register(CopybookModule())
    registry.register(DrawingModule())
    registry.register(
        RetellingModule(llm=deps.llm, embedder=deps.embedder, store=deps.embeddings)
    )
    return registry
