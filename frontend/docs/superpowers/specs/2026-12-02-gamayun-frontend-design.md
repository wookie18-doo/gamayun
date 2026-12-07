# Gamayun web panel: frontend design

## Intent
Web panel for parents of the Gamayun system (Telegram bot with weekly tasks
for a child). The parent plans the week, reviews submissions, manages the
task base, family and invites. Source of truth: `Гамаюн — веб-панель.html`
(visual design), `docs/road_map.md`, `docs/technical_description.md` (§8.2
API table), backend in `../backend` (FastAPI, OpenAPI at `/api/openapi.json`).

## Decisions (by the user)
- React 19.3, Vite, Tailwind CSS 4, shadcn/ui (themed components).
- Architecture copied from `/home/oper/pet_projects/ares/ares_frontend`:
  Feature-Sliced Design layers, ESLint boundaries, `shared/api` http client
  with single-flight refresh, Jotai store, TanStack Query, react-hook-form +
  zod, sonner, Vitest + MSW.
- Routing: react-router (not TanStack Router).
- UI is multilanguage-ready (i18next, keys in `shared/i18n`), only `ru`
  is shipped now.
- All six screens are built in one pass against the real API:
  Неделя, Проверка, План, Задачники и база, Прогресс, Семья
  (plus login/registration, invite-code registration).

## Decisions (by the builder, to be checked)
- Types generated from backend `openapi.json` via `openapi-typescript`.
- Design tokens (colors, fonts Onest / JetBrains Mono / Marck Script,
  light and dark themes) from the design file become CSS variables mapped
  to shadcn tokens in Tailwind 4 `@theme`.
- Dev server proxies `/api` to the backend; production is nginx static
  served from the same domain (no CORS), JWT in `Authorization`.
- Podman, not docker, for any container work; no git operations.

## Non-goals
Mobile app, child-facing UI (child works in the bot), subscription UI,
languages other than Russian.

## Anti-goals
Raw hex colors / palette classes outside the theme; sideways imports
between FSD slices; hand-written API types that drift from OpenAPI.

## Left to the builder
Exact slice split, component API, test depth, handling of endpoints the
backend does not expose yet (show an honest empty/error state).
