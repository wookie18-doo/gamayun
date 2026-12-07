# gamayun

Backend for Gamayun: a FastAPI REST API, a Telegram bot (aiogram), and
Taskiq background jobs on PostgreSQL (with pgvector) and Redis.

## Services

Defined in `docker-compose.yml`; the local podman stack with `.env` is `docker-compose.local.yml`
(`podman compose -f docker-compose.local.yml up --build`):

| Service | Purpose |
| --- | --- |
| `api` | FastAPI app (`uvicorn app.main:app --reload`) on port 8000 |
| `taskiq-worker` | Taskiq worker (`app.tasks.broker:broker`) |
| `taskiq-scheduler` | Taskiq scheduler (`app.tasks.scheduler:scheduler`); run exactly one instance |
| `bot` | Telegram bot (`python -m app.bot`), forced to `GAMAYUN_TG_MODE=polling` in compose |
| `db` | `pgvector/pgvector:pg18`, no published port |
| `redis` | `redis:8.4.0`, no published port |

All commands below use podman.

```bash
podman compose up -d --wait db redis   # only infrastructure, for local tests
podman compose up --build              # the whole stack
podman compose build                   # after changing pyproject.toml/uv.lock
```

Health check: `GET http://localhost:8000/v1/monitoring/health` returns 200.
Swagger docs are at `/api/docs`.

## Local development

This project uses [uv](https://docs.astral.sh/uv/). `uv.lock` must be
regenerated after the dependency changes (pgvector image, taskiq, aiogram,
import-linter):

```bash
uv lock && uv sync
uv run uvicorn app.main:app --reload
```

## Checks

Start `db` and `redis` first (see above), then:

```bash
uv run pytest
uv run ruff check app tests
uv run ruff format --check app tests
uv run mypy app tests
uv run lint-imports
```

Tests run against the `gamayun_test` database (set in `pyproject.toml`).
`tests/evals` is excluded by default; run it with a dataset of your own photos:
`GAMAYUN_EVALS_DATASET=cases.jsonl uv run pytest tests/evals -m evals -s`.

## Configuration

Settings are read from environment variables with the `GAMAYUN_` prefix
(and from `.env`), see `app/config/settings.py`.

| Group | Variables |
| --- | --- |
| App | `GAMAYUN_ENVIRONMENT`, `GAMAYUN_LOG_LEVEL` |
| Users/auth | `GAMAYUN_USERS_SECRET`, `GAMAYUN_USERS_*_LIFETIME_SECONDS`, cookie names |
| Database | `GAMAYUN_DB_HOST`, `_PORT`, `_USER`, `_PASS`, `_BASE`, `_ECHO` |
| Redis | `GAMAYUN_REDIS_HOST`, `_PORT`, `_USER`, `_PASS`, `_BASE` |
| Invites | `GAMAYUN_INVITE_SECRET` (required to use invites), `_INVITE_TTL_HOURS` (72), `_INVITE_MAX_ATTEMPTS_PER_HOUR` (5) |
| Accounts | `GAMAYUN_CHILD_EMAIL_DOMAIN` (`gamayun.inbox`) |
| Web panel | `GAMAYUN_PUBLIC_URL` (links in bot messages) |
| LLM | `GAMAYUN_OPENROUTER_API_KEY`, `_OPENROUTER_BASE_URL`, `_LLM_MODEL_CHECK`, `_LLM_MODEL_GENERATE`, `_LLM_MODEL_TRANSLATE`, `_LLM_MODEL_CHEAP`, `_LLM_TIMEOUT_S`, `_LLM_MAX_CONCURRENCY` |
| Embeddings | `GAMAYUN_EMB_BASE_URL`, `_EMB_MODEL` (`google/gemini-embedding-2`), `_EMB_DIM` (1536) |
| Speech to text | `GAMAYUN_GROQ_API_KEY`, `_GROQ_BASE_URL`, `_STT_MODEL` (`whisper-large-v3`), `_STT_TIMEOUT_S` |
| Translation | `GAMAYUN_DEEPL_API_KEY`, `_DEEPL_SERVER_URL`, `_DEEPL_GLOSSARY_IDS` (JSON, e.g. `{"ru-sl": "id"}`) |
| Languages | `GAMAYUN_SUPPORTED_LANGUAGES` (JSON list, default `["ru","sl"]`) |
| Storage | `GAMAYUN_STORAGE_BACKEND` (`local`/`s3`), `_STORAGE_PATH`, `_STORAGE_SIGN_SECRET` (local signed links), `_S3_ENDPOINT`, `_S3_BUCKET`, `_S3_KEY`, `_S3_SECRET`, `_FILE_RETENTION_DAYS` (90), `_MAX_UPLOAD_MB` (50), `_FILE_LINK_TTL_S` |
| Planning / checking | `GAMAYUN_DEFAULT_WEEKLY_TOTAL`, `_AI_LOW_CONFIDENCE` (0.7), `_RETELL_SENTENCE_THRESHOLD` (0.6) |
| Copybook samples | `GAMAYUN_COPYBOOK_FONT_PATH` (a handwriting font with Cyrillic and Slovene glyphs) |
| Telegram | `GAMAYUN_TG_BOT_TOKEN`, `GAMAYUN_TG_BOT_USERNAME`, `GAMAYUN_TG_MODE` (`webhook` or `polling`, default `webhook`), `GAMAYUN_TG_WEBHOOK_BASE_URL`, `GAMAYUN_TG_WEBHOOK_PATH`, `GAMAYUN_TG_WEBHOOK_SECRET` |

In `webhook` mode the bot refuses to start unless `TG_WEBHOOK_BASE_URL`,
`TG_WEBHOOK_PATH` and `TG_WEBHOOK_SECRET` are set. It serves
`/tg/<TG_WEBHOOK_PATH>` on port 8080 and registers that URL with Telegram.
In `polling` mode it deletes the webhook and polls.

Example `.env`:

```bash
GAMAYUN_ENVIRONMENT="dev"
GAMAYUN_TG_BOT_TOKEN="123456:replace-me"
GAMAYUN_TG_MODE="polling"
```

## Project structure

```
app
├── api        # REST routers (v1/<name>/{routes,schema}.py), dependencies, middlewares
├── bot        # aiogram bot: routers (onboarding, week, task, submit, parent), presenters
├── tasks      # Taskiq broker, scheduler and tasks (planning, checking, content, notify, maintenance)
├── services   # Business logic: family/invites, content (books, import, generation, translation),
│              # planning (plan, planner, weeks, tick), checking (submit, AI check, review),
│              # subjects (math, spelling, copybook, drawing, retelling), notifications, progress
├── dal        # ORM-specific queries
├── libs       # Integrations: redis, jobs, llm, embeddings, stt, translation, storage,
│              # documents (PDF), imaging (Pillow), language (lexicons, sentences), telegram
├── db         # Engine/session, models, alembic migrations
├── config     # settings.py
├── lifespan.py, main.py, log.py
tests
├── unit, integration   # run with `uv run pytest`
└── evals               # manual accuracy run of the vision check (`-m evals`)
```

## First run checklist

1. `uv lock && uv sync` (dependencies were edited by hand, the lock is stale).
2. `podman compose up -d --wait db redis`, recreate `db` on the pgvector image.
3. `uv run alembic upgrade head` (in compose: `exec api alembic upgrade head`).
4. `uv run pytest`, `uv run ruff format app tests`, `uv run ruff check app tests`,
   `uv run mypy app tests`, `uv run lint-imports`. The code was written without
   running anything, so expect small fixes on the first run.
5. Set `GAMAYUN_USERS_SECRET`, `GAMAYUN_INVITE_SECRET`, `GAMAYUN_TG_BOT_TOKEN`,
   `GAMAYUN_TG_BOT_USERNAME`, `GAMAYUN_OPENROUTER_API_KEY`, and
   `GAMAYUN_STORAGE_SIGN_SECRET` for the local storage backend.
6. Optional: `GAMAYUN_DEEPL_API_KEY` (translation), `GAMAYUN_GROQ_API_KEY` (voice retelling).
7. Behind a reverse proxy run uvicorn with `--proxy-headers` and
   `--forwarded-allow-ips` limited to the proxy network, otherwise the invite
   rate limit sees one client for everybody.

### Dictionaries for spelling tasks

Spelling checks and generation use `lexicon_form`. Russian checks go through
pymorphy3, but listing the words that can be made from a word needs a word
list too. Load dictionaries from tab-separated files (`form`, `lemma`, optional
`pos`; convert Sloleks to this shape first):

```bash
uv run python -m app.services.language.import_lexicon sl sloleks.tsv
uv run python -m app.services.language.import_lexicon ru ru-words.tsv
```

### Changing the embedding model

Change `GAMAYUN_EMB_MODEL`/`GAMAYUN_EMB_DIM`, add an Alembic migration that
resizes `exercise_embedding.vector`, then kick the `embeddings.reindex` task.
Until a text is recomputed, retelling checks embed its source on the fly.

### Telegram Login and the asyncpg/pgvector codec

If vector inserts fail with an encode error on the first run, register the
pgvector codec on connect (`pgvector.asyncpg.register_vector`) in
`app/db/sql/db.py` and the test engine in `tests/conftest.py`.

## Layer rules

Enforced by `uv run lint-imports` (contracts in `pyproject.toml`):

* Layers, top to bottom: `api | bot | tasks`, then `services`, then
  `dal | libs`, then `db`. A layer may import only from layers below it;
  siblings on one level do not import each other.
* `services`, `dal` and `libs` must not import `fastapi`, `aiogram` or
  `taskiq`.
* `fastapi.Depends` is used only in `app/api/dependencies/`.
* Permission decisions live in services; each transport only maps them to
  its own error type.

## Migrations

```bash
alembic upgrade head
alembic downgrade base
alembic revision --autogenerate -m "message"
```

Migrations are run manually: `exec api alembic upgrade head` inside the stack.

## Pre-commit

```bash
pre-commit install
```

Runs mypy and ruff (see `.pre-commit-config.yaml`).
