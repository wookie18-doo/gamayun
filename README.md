# Gamayun

Weekly study tasks for children, with a Telegram bot and a web panel for
parents.

Parents build a task base and a weekly plan, the child gets tasks and sends
answers in Telegram, submissions are checked with AI help, and parents review
the results in the web panel.

## Features

- Subjects: math, spelling, copybook, drawing and retelling
- Task base built from imported books and generated exercises, with translation
- Weekly planning, scheduled delivery and notifications
- AI checking of submissions with parent review, including voice retelling
- Family accounts with invites, and progress tracking
- Russian and Slovene by default

## Repository layout

| Path | Contents |
| --- | --- |
| [`backend/`](backend/README.md) | FastAPI REST API, aiogram bot, Taskiq jobs; PostgreSQL (pgvector) and Redis |
| [`frontend/`](frontend/README.md) | React 19 + TypeScript web panel (Vite, Tailwind CSS, shadcn/ui) |

## Quick start

You need [podman](https://podman.io/), [uv](https://docs.astral.sh/uv/),
Node.js with npm, and a Telegram bot token.

### Backend

Create `backend/.env`:

```bash
GAMAYUN_ENVIRONMENT="dev"

GAMAYUN_DB_HOST="gamayun-db"
GAMAYUN_DB_PORT="5432"
GAMAYUN_DB_USER="gamayun"
GAMAYUN_DB_PASS="replace-me"
GAMAYUN_DB_BASE="gamayun"
POSTGRES_USER="gamayun"
POSTGRES_PASSWORD="replace-me"
POSTGRES_DB="gamayun"
GAMAYUN_DB_DATA_PATH="./var/db"

GAMAYUN_REDIS_HOST="gamayun-redis"
GAMAYUN_REDIS_PORT="6379"
GAMAYUN_REDIS_DATA_PATH="./var/redis"

GAMAYUN_USERS_SECRET="replace-me"
GAMAYUN_INVITE_SECRET="replace-me"
GAMAYUN_STORAGE_BACKEND="local"
GAMAYUN_STORAGE_PATH="./var/files"
GAMAYUN_STORAGE_SIGN_SECRET="replace-me"

GAMAYUN_TG_BOT_TOKEN="123456:replace-me"
GAMAYUN_TG_BOT_USERNAME="your_bot"
GAMAYUN_TG_MODE="polling"

GAMAYUN_OPENROUTER_API_KEY="replace-me"
```

Then start the stack and apply migrations:

```bash
cd backend
mkdir -p var/db var/redis var/files
uv lock
podman compose -f docker-compose.local.yml up --build -d
podman compose -f docker-compose.local.yml exec api alembic upgrade head
```

The API listens on http://localhost:8000, with Swagger docs at `/api/docs`.

### Frontend

```bash
cd frontend
cp .env.example .env
npm ci
npm start
```

The web panel opens on http://localhost:3000.

All settings, checks and development notes are in the
[backend](backend/README.md) and [frontend](frontend/README.md) READMEs.

## Contributing

Issues and pull requests are welcome. By submitting a contribution you allow
the author to use and relicense it, including commercially (section 5 of the
[license](LICENSE)).

## License

[Gamayun Non-Commercial Share-Alike License 1.0](LICENSE),
© 2026 Grigorii Novikov.

In short (the license text is what counts):

- Free to use, modify and share for non-commercial purposes.
- Forks, and modified versions that others use, must publish their source under
  the same license.
- Commercial use is reserved to the author. To ask for permission, contact
  [wookie18-doo](https://github.com/wookie18-doo).

The source is public, but because commercial use is restricted this is
"source-available" software, not open source as defined by the
[OSI](https://opensource.org/osd).

Third-party dependencies keep their own licenses.
