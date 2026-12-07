"""Catalog, book and exercise tables with subject and task type seeds.

Revision ID: c9e3a7b5d128
Revises: b8d2f6a4c917
Create Date: 2026-11-23 14:00:00.000000

"""

import sqlalchemy as sa
from alembic import op
from pgvector.sqlalchemy import Vector
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = "c9e3a7b5d128"
down_revision = "b8d2f6a4c917"
branch_labels = None
depends_on = None

_GRADES = ("preschool", *(f"g{n}" for n in range(1, 12)))
_LANGUAGES = ("ru", "sl", "en")
_NEW_ENUMS = {
    "track": ("regular", "olympiad"),
    "check_mode": ("auto", "parent_only", "assisted"),
    "submission_kind": ("photo", "voice"),
    "book_visibility": ("family", "public"),
    "book_status": ("uploaded", "importing", "ready", "failed"),
    "page_kind": ("exercises", "answers", "theory"),
    "exercise_status": ("candidate", "approved", "rejected"),
    "exercise_origin": ("book", "generated", "edited", "translated"),
    "embedding_purpose": ("full", "sentence"),
}
_SUBJECTS = (
    ("math", "Математика"),
    ("spelling", "Правописание"),
    ("copybook", "Прописи"),
    ("drawing", "Рисование"),
    ("retelling", "Пересказ"),
)
# columns: subject, code, name, check mode, submission kind, translatable
_TASK_TYPES = (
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
_TOPICS = (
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


def _timestamps() -> list[sa.Column]:
    return [
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    ]


def _enum(name: str, **kwargs: object) -> postgresql.ENUM:
    if name == "grade":
        values = _GRADES
    elif name == "language":
        values = _LANGUAGES
    else:
        values = _NEW_ENUMS[name]
    return postgresql.ENUM(*values, name=name, create_type=False, **kwargs)


def _seed_catalog() -> None:
    bind = op.get_bind()
    for code, name in _SUBJECTS:
        bind.execute(
            sa.text("INSERT INTO subject (code, name) VALUES (:code, :name)"),
            {"code": code, "name": name},
        )
    for subject, code, name, check_mode, submission_kind, translatable in _TASK_TYPES:
        bind.execute(
            sa.text(
                "INSERT INTO task_type (subject_id, code, name, check_mode, "
                "submission_kind, translatable) "
                "SELECT s.id, :code, :name, CAST(:check_mode AS check_mode), "
                "CAST(:submission_kind AS submission_kind), :translatable "
                "FROM subject s WHERE s.code = :subject"
            ),
            {
                "subject": subject,
                "code": code,
                "name": name,
                "check_mode": check_mode,
                "submission_kind": submission_kind,
                "translatable": translatable,
            },
        )
    for subject, code, parent, name in _TOPICS:
        bind.execute(
            sa.text(
                "INSERT INTO topic (subject_id, parent_id, code, name) "
                "SELECT s.id, "
                "(SELECT t.id FROM topic t "
                "WHERE t.subject_id = s.id AND t.code = :parent), "
                ":code, :name FROM subject s WHERE s.code = :subject"
            ),
            {"subject": subject, "parent": parent, "code": code, "name": name},
        )


def upgrade() -> None:
    """Run the migration."""
    bind = op.get_bind()
    for name in _NEW_ENUMS:
        _enum(name).create(bind, checkfirst=True)

    op.create_table(
        "subject",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("code", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("is_enabled", sa.Boolean(), server_default=sa.true(), nullable=False),
        *_timestamps(),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("code"),
    )
    op.create_table(
        "task_type",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("subject_id", sa.Integer(), nullable=False),
        sa.Column("code", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("check_mode", _enum("check_mode"), nullable=False),
        sa.Column("submission_kind", _enum("submission_kind"), nullable=False),
        sa.Column("translatable", sa.Boolean(), nullable=False),
        sa.Column("is_enabled", sa.Boolean(), server_default=sa.true(), nullable=False),
        *_timestamps(),
        sa.ForeignKeyConstraint(["subject_id"], ["subject.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("subject_id", "code"),
    )
    op.create_index(op.f("ix_task_type_subject_id"), "task_type", ["subject_id"])
    op.create_table(
        "topic",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("subject_id", sa.Integer(), nullable=False),
        sa.Column("parent_id", sa.Integer(), nullable=True),
        sa.Column("code", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        *_timestamps(),
        sa.ForeignKeyConstraint(["subject_id"], ["subject.id"]),
        sa.ForeignKeyConstraint(["parent_id"], ["topic.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("subject_id", "code"),
    )
    op.create_index(op.f("ix_topic_subject_id"), "topic", ["subject_id"])
    op.create_index(op.f("ix_topic_parent_id"), "topic", ["parent_id"])
    _seed_catalog()

    op.create_table(
        "book",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("family_id", sa.Uuid(), nullable=False),
        sa.Column("uploaded_by", sa.Uuid(), nullable=True),
        sa.Column(
            "visibility",
            _enum("book_visibility"),
            server_default="family",
            nullable=False,
        ),
        sa.Column("title", sa.String(length=300), nullable=False),
        sa.Column("author", sa.String(length=300), nullable=True),
        sa.Column("subject_id", sa.Integer(), nullable=False),
        sa.Column("grade", _enum("grade"), nullable=False),
        sa.Column("track", _enum("track"), server_default="regular", nullable=False),
        sa.Column("language", _enum("language"), nullable=False),
        sa.Column("file_key", sa.String(length=500), nullable=False),
        sa.Column(
            "status", _enum("book_status"), server_default="uploaded", nullable=False
        ),
        sa.Column("pages_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("translation_of_id", sa.Uuid(), nullable=True),
        *_timestamps(),
        sa.ForeignKeyConstraint(["family_id"], ["family.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["uploaded_by"], ["user.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["subject_id"], ["subject.id"]),
        sa.ForeignKeyConstraint(
            ["translation_of_id"], ["book.id"], ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_book_family_id"), "book", ["family_id"])
    op.create_index(
        "ix_book_visibility_subject_grade_language",
        "book",
        ["visibility", "subject_id", "grade", "language"],
    )
    op.create_table(
        "book_page",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("book_id", sa.Uuid(), nullable=False),
        sa.Column("page_no", sa.Integer(), nullable=False),
        sa.Column("kind", _enum("page_kind"), nullable=True),
        sa.Column("image_key", sa.String(length=500), nullable=False),
        sa.Column("text", sa.Text(), nullable=True),
        *_timestamps(),
        sa.ForeignKeyConstraint(["book_id"], ["book.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("book_id", "page_no"),
    )
    op.create_index(op.f("ix_book_page_book_id"), "book_page", ["book_id"])

    op.create_table(
        "exercise",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("family_id", sa.Uuid(), nullable=True),
        sa.Column("book_id", sa.Uuid(), nullable=True),
        sa.Column("book_page_id", sa.Uuid(), nullable=True),
        sa.Column("number_in_book", sa.String(length=32), nullable=True),
        sa.Column("subject_id", sa.Integer(), nullable=False),
        sa.Column("task_type_id", sa.Integer(), nullable=False),
        sa.Column("topic_id", sa.Integer(), nullable=True),
        sa.Column("grade", _enum("grade"), nullable=False),
        sa.Column("track", _enum("track"), server_default="regular", nullable=False),
        sa.Column("level", sa.Integer(), server_default="1", nullable=False),
        sa.Column("language", _enum("language"), nullable=False),
        sa.Column(
            "status",
            _enum("exercise_status"),
            server_default="candidate",
            nullable=False,
        ),
        sa.Column("origin", _enum("exercise_origin"), nullable=False),
        sa.Column("parent_exercise_id", sa.Uuid(), nullable=True),
        sa.Column("translation_of_id", sa.Uuid(), nullable=True),
        sa.Column("body", postgresql.JSONB(), nullable=False),
        sa.Column("answer", postgresql.JSONB(), nullable=True),
        sa.Column("solution", sa.Text(), nullable=True),
        sa.Column(
            "hints",
            sa.ARRAY(sa.Text()),
            server_default=sa.text("'{}'"),
            nullable=False,
        ),
        *_timestamps(),
        sa.ForeignKeyConstraint(["family_id"], ["family.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["book_id"], ["book.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(
            ["book_page_id"], ["book_page.id"], ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(["subject_id"], ["subject.id"]),
        sa.ForeignKeyConstraint(["task_type_id"], ["task_type.id"]),
        sa.ForeignKeyConstraint(["topic_id"], ["topic.id"]),
        sa.ForeignKeyConstraint(
            ["parent_exercise_id"], ["exercise.id"], ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(
            ["translation_of_id"], ["exercise.id"], ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "translation_of_id",
            "language",
            "family_id",
            name="uq_exercise_translation_of_language_family",
        ),
        sa.CheckConstraint("level BETWEEN 1 AND 10", name="ck_exercise_level"),
    )
    op.create_index(op.f("ix_exercise_family_id"), "exercise", ["family_id"])
    op.create_index(op.f("ix_exercise_book_id"), "exercise", ["book_id"])
    op.create_index(
        "ix_exercise_selection",
        "exercise",
        [
            "subject_id",
            "task_type_id",
            "grade",
            "track",
            "language",
            "status",
            "level",
        ],
    )
    op.create_table(
        "exercise_media",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("exercise_id", sa.Uuid(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("storage_key", sa.String(length=500), nullable=False),
        sa.Column("mime", sa.String(length=100), nullable=False),
        *_timestamps(),
        sa.ForeignKeyConstraint(["exercise_id"], ["exercise.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_exercise_media_exercise_id"), "exercise_media", ["exercise_id"]
    )
    op.create_table(
        "exercise_embedding",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("exercise_id", sa.Uuid(), nullable=False),
        sa.Column("purpose", _enum("embedding_purpose"), nullable=False),
        sa.Column("idx", sa.Integer(), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("model", sa.String(length=100), nullable=False),
        sa.Column("dim", sa.Integer(), nullable=False),
        sa.Column("vector", Vector(1536), nullable=False),
        *_timestamps(),
        sa.ForeignKeyConstraint(["exercise_id"], ["exercise.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_exercise_embedding_exercise_id"),
        "exercise_embedding",
        ["exercise_id"],
    )
    op.create_table(
        "llm_call",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("purpose", sa.String(length=100), nullable=False),
        sa.Column("model", sa.String(length=100), nullable=False),
        sa.Column("tokens_in", sa.Integer(), nullable=False),
        sa.Column("tokens_out", sa.Integer(), nullable=False),
        sa.Column("cost", sa.Numeric(12, 6), nullable=False),
        sa.Column("latency_ms", sa.Integer(), nullable=False),
        sa.Column("family_id", sa.Uuid(), nullable=True),
        sa.Column("ref_id", sa.Uuid(), nullable=True),
        *_timestamps(),
        sa.ForeignKeyConstraint(["family_id"], ["family.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_llm_call_family_id"), "llm_call", ["family_id"])


def downgrade() -> None:
    """Undo the migration."""
    for table in (
        "llm_call",
        "exercise_embedding",
        "exercise_media",
        "exercise",
        "book_page",
        "book",
        "topic",
        "task_type",
        "subject",
    ):
        op.drop_table(table)
    for name in _NEW_ENUMS:
        op.execute(f"DROP TYPE IF EXISTS {name}")
