from sqlmodel.ext.asyncio.session import AsyncSession

from app.db.sql.models.catalog import Subject, TaskType, Topic
from app.db.sql.models.enums import CheckMode, SubmissionKind
from app.db.sql.models.role_based import Permission, Role, RolePermission

_PARENT_PERMISSIONS = (
    "invite:child",
    "child:manage",
    "week:edit",
    "week:approve",
    "review:verdict",
    "content:manage",
    "progress:view",
)

ROLE_PERMISSIONS: dict[str, tuple[str, ...]] = {
    "owner": (
        "family:manage",
        "member:manage",
        "invite:parent",
        *_PARENT_PERMISSIONS,
    ),
    "parent": _PARENT_PERMISSIONS,
    "child": ("progress:view", "assignment:view_own", "submission:create_own"),
}


async def seed_roles_and_permissions(session: AsyncSession) -> None:
    """
    Insert roles, permissions and their links; mirrors the migration.

    Used by the test database, which is built with ``create_all`` and so
    never runs the seeding migration.

    :param session: session to write with; the caller commits.
    """
    permission_names = sorted(
        {name for names in ROLE_PERMISSIONS.values() for name in names}
    )
    permissions = {name: Permission(name=name) for name in permission_names}
    roles = {name: Role(name=name) for name in ROLE_PERMISSIONS}
    session.add_all([*permissions.values(), *roles.values()])
    await session.flush()
    for role_name, names in ROLE_PERMISSIONS.items():
        role_id = roles[role_name].id
        for name in names:
            permission_id = permissions[name].id
            if role_id is None or permission_id is None:
                raise RuntimeError(name)
            session.add(RolePermission(role_id=role_id, permission_id=permission_id))
    await session.flush()


SUBJECTS: tuple[tuple[str, str], ...] = (
    ("math", "Математика"),
    ("spelling", "Правописание"),
    ("copybook", "Прописи"),
    ("drawing", "Рисование"),
    ("retelling", "Пересказ"),
)

# columns: subject, code, name, check mode, submission kind, translatable
TASK_TYPES: tuple[tuple[str, str, str, str, str, bool], ...] = (
    ("math", "numeric", "Числовой ответ", "auto", "photo", True),
    ("math", "expression", "Выражение", "auto", "photo", True),
    ("math", "combinatorics", "Комбинаторика", "auto", "photo", True),
    ("math", "logic", "Логическая задача", "auto", "photo", True),
    ("math", "partition", "Разрезание и раскладка", "auto", "photo", True),
    ("math", "geometry", "Геометрия", "auto", "photo", True),
    ("spelling", "missing_letter", "Пропущенная буква", "auto", "photo", False),
    ("spelling", "missing_word", "Пропущенное слово", "auto", "photo", False),
    ("spelling", "anagram", "Анаграмма", "auto", "photo", False),
    ("spelling", "words_from_word", "Слова из слова", "auto", "photo", False),
    ("copybook", "letter", "Буква", "parent_only", "photo", False),
    ("copybook", "joining", "Соединения", "parent_only", "photo", False),
    ("copybook", "word", "Слово", "parent_only", "photo", False),
    ("drawing", "copy_picture", "Срисовать картинку", "parent_only", "photo", True),
    ("retelling", "retell", "Пересказ", "assisted", "voice", True),
)

# columns: subject, code, parent code in subject or None, name
TOPICS: tuple[tuple[str, str, str | None, str], ...] = (
    ("math", "arithmetic", None, "Арифметика"),
    ("math", "addition_subtraction", "arithmetic", "Сложение и вычитание"),
    ("math", "multiplication_division", "arithmetic", "Умножение и деление"),
    ("math", "word_problems", None, "Текстовые задачи"),
    ("math", "combinatorics", None, "Комбинаторика"),
    ("math", "logic", None, "Логика"),
    ("math", "geometry", None, "Геометрия"),
    ("math", "partition_layouts", None, "Разрезание и раскладки"),
    ("spelling", "unstressed_vowels", None, "Безударные гласные"),
    ("spelling", "paired_consonants", None, "Парные согласные"),
    ("spelling", "word_building", None, "Составление слов"),
    ("copybook", "letters", None, "Буквы"),
    ("copybook", "joinings", None, "Соединения букв"),
    ("copybook", "words", None, "Слова"),
    ("drawing", "shapes", None, "Фигуры и узоры"),
    ("drawing", "animals", None, "Животные"),
    ("drawing", "objects", None, "Предметы"),
    ("retelling", "fairy_tales", None, "Сказки"),
    ("retelling", "stories", None, "Рассказы"),
    ("retelling", "nature", None, "Природа"),
)


async def seed_catalog(session: AsyncSession) -> None:
    """
    Insert subjects, task types and topics; mirrors the migration.

    Used by the test database, which is built with ``create_all`` and so
    never runs the seeding migration.

    :param session: session to write with; the caller commits.
    """
    subjects = {code: Subject(code=code, name=name) for code, name in SUBJECTS}
    session.add_all(subjects.values())
    await session.flush()

    def subject_id(code: str) -> int:
        value = subjects[code].id
        if value is None:
            raise RuntimeError(code)
        return value

    for subject, code, name, check_mode, submission_kind, translatable in TASK_TYPES:
        session.add(
            TaskType(
                subject_id=subject_id(subject),
                code=code,
                name=name,
                check_mode=CheckMode(check_mode),
                submission_kind=SubmissionKind(submission_kind),
                translatable=translatable,
            )
        )
    topics: dict[tuple[str, str], Topic] = {}
    for subject, code, parent, name in TOPICS:
        parent_id = topics[subject, parent].id if parent is not None else None
        topic = Topic(
            subject_id=subject_id(subject), parent_id=parent_id, code=code, name=name
        )
        session.add(topic)
        await session.flush()
        topics[subject, code] = topic
