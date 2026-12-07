# Gamayun Frontend Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build the Gamayun parent web panel (6 screens + auth) against the real backend API.

**Architecture:** Feature-Sliced Design copied from `/home/oper/pet_projects/ares/ares_frontend` (layers `app > pages > widgets > features > entities > shared`, enforced by `eslint-plugin-boundaries`). Types come from `docs/openapi.json` via `openapi-typescript`; a typed `HttpClient` with single-flight token refresh (ported from Ares `src/shared/api`) wraps `fetch`; server state in TanStack Query, session/theme in Jotai.

**Tech Stack:** react@19.3.1, react-dom, vite@8, tailwindcss@4 (+`@tailwindcss/vite`), shadcn/ui (CLI `shadcn@latest`), react-router-dom, @tanstack/react-query, jotai, react-hook-form + zod, i18next + react-i18next, sonner, lucide-react, vitest + @testing-library + msw, openapi-typescript.

**Spec:** `docs/superpowers/specs/2026-12-02-gamayun-frontend-design.md`. Visual source: `Гамаюн — веб-панель.html` (6 nested pages; extracted copies may be regenerated, see Task 2). Backend contract: `docs/openapi.json` (snapshot of `../backend` `app.openapi()`, 47 paths, prefix `/api/v1`).

## Global Constraints

- User CLAUDE.md: imports only at top of file; new functions/classes/objects are added at the END of a file; comments max one line, ≤80 chars, only for non-obvious WHY; use `podman`, never `docker`, and ask before running any container; never run `git add/commit/push/pull` (folder is not a git repo; skip all commit steps).
- Working dir `/home/oper/pet_projects/gamayun/frontend` is the project root (package.json lives there). Copy Ares tooling configs (`eslint.config.mjs`, `tsconfig.json`, `vite.config.ts`, `src/shared/testing/*`) and adapt; drop Ares-only legacy blocks (no `legacy` layer here).
- UI language: Russian only, but every user-visible string goes through `t('ns.key')` from `src/shared/i18n`; locale file `src/shared/i18n/locales/ru.ts`.
- No raw hex colors and no Tailwind palette classes (`bg-blue-500`) in `src/**` except `src/app/styles/tokens.css`; use theme token classes (Ares ESLint selectors `COLOR_SELECTORS`).
- `interface` over inline object types; no `any`; `max-len` 140 (comments 80).
- API base: `VITE_API_BASE` default `/api`; Vite dev proxy `/api` → `VITE_BACKEND_URI` (default `http://localhost:8000`). JWT in `Authorization: Bearer`.
- Auth endpoints: `POST /api/v1/users/register`, `POST /api/v1/auth/login` (`LoginRequest{email,password}` → `TokenResponse{access_token,refresh_token?}`), `POST /api/v1/auth/refresh` (`{refresh_token}`), `GET /api/v1/me`.
- Enums (from openapi): `Role owner|parent|child`; `Grade preschool,g1..g11`; `Language ru|sl|en`; `Track regular|olympiad`; `WeekStatus draft|scheduled|sent|closed`; `AssignmentStatus draft|approved|issued|submitted|awaiting_parent|done|not_done|carried_over`; `VerdictResult correct|incorrect|unreadable|needs_parent|done|not_done`; `ParentGrade excellent|good|again`; `ExerciseStatus candidate|approved|rejected`; `BookStatus uploaded|importing|ready|failed`; `BookVisibility family|public`; `BookScope family|public|all`.
- Design tokens (dark theme exact, from design): `--bg #0E1015, --surface #161921, --surface-2 #1C2029, --ink #E8EAF0, --ink-2 #C3C8D3, --ink-3 #AAB0BD, --muted #969DAB, --border #2A2F3A, --subtle #222630, --field-border #353B48, --strong-border #4A5161, --accent #4F67E8, --accent-hover #6178F0, --accent-fg #8FA0FF, --accent-fg-hover #B3BFFF, --accent-soft #1E2547, --accent-line #33407A, --warn-soft #3A2A0E, --warn-fg #F2C27A, --ok-soft #12301F, --ok-fg #7FD3A3, --ok-line #3E9E6C, --bad-soft #3A1714, --bad-fg #F4A39A, --bad #C8372B, --teal-soft #0F2E2C, --teal-fg #7DD6CC, --teal #2BA89C, --violet-soft #2A1F45, --violet-fg #C7B2F2, --violet #8F68E0, --pink-soft #3A1626, --pink-fg #F3A3C3, --pink #D4467F, --orange-soft #3A2510, --orange-fg #F1B57A, --orange #D9782A`. **Light theme values are corrupted in the export (self-referencing); only `--surface #FFFFFF, --on-ink #FFFFFF, --on-accent #FFFFFF` and page bg `#FAF9F5` survive. Light values are the builder's derivation (mark them in tokens.css as derived) and are reported to the user.** Fonts: Onest (UI), JetBrains Mono (codes/numbers), Marck Script (copybook samples). Radii: buttons 10px, cards 14px, fields 8px; min control height 44px (buttons), 40px (fields).
- Shell layout: left nav 248px (logo, child switcher, 6 nav items with icons, user block + theme toggle), main padding `28px 36px`. Nav order/labels: Неделя, Проверка (badge = review-queue count), План, Задачники и база, Прогресс, Семья.

## Review Focus

- Expired/invalid refresh token mid-session → single logout, redirect to `/login`, no refresh loop (Task 3 test).
- Family without any child yet → every child-scoped screen shows an empty state with a link to Семья → «Добавить ребёнка», not a crash (Task 6 test).
- Backend 4xx/5xx or network failure on a page → inline error with retry, toast once (Task 3/7 tests).
- Role `child` or a `parent` without a permission (e.g. 403 on family edit) → controls hidden/disabled, 403 shown as message, not a blank page (Task 12 test).
- Week with `shortfalls` (not enough exercises) and weeks with zero assignments render an explanatory banner/empty state (Task 8 test).

---

### Task 1: Scaffold, tooling, tokens, shadcn

**Files:**
- Create: `package.json`, `index.html`, `vite.config.ts`, `tsconfig.json`, `eslint.config.mjs`, `components.json`, `.env.example`, `.gitignore`, `src/app/styles/tokens.css`, `src/app/styles/index.css`, `src/vite-env.d.ts`, `src/shared/ui/*` (shadcn), `src/shared/lib/cn.ts`
- Test: `src/shared/config/theme.test.ts`

**Interfaces:**
- Produces: alias `@/` → `src`; npm scripts `start|build|typecheck|lint|test|api:types`; `cn(...inputs): string` in `@/shared/lib`; shadcn components (button, input, textarea, label, card, badge, skeleton, table, tabs, dialog, select, checkbox, popover, dropdown-menu, tooltip, sonner, switch, progress, separator, sheet, scroll-area, alert) exported from `@/shared/ui` index; theme tokens as Tailwind colors (`bg-background`, `text-foreground`, `bg-accent-soft`, `text-ok-fg`, `bg-subject-math`, …).

- [ ] **Step 1:** Initialise project in the working dir (non-interactive): create `package.json` modeled on Ares (name `gamayun_frontend`, scripts as above, `api:types` = `openapi-typescript docs/openapi.json -o src/shared/api/generated/schema.d.ts`), with `react@19.3.1`, `react-dom@19.3.1`, `vite@^8`, `tailwindcss@^4`, `@tailwindcss/vite`, `@vitejs/plugin-react`, versions of the rest taken from Ares package.json (react-router-dom `^6`, `@types/react@^19`). Run `npm install`. Expected: exit 0.
- [ ] **Step 2:** Run `npx shadcn@latest init` with `components.json` pointing ui to `src/shared/ui`, utils to `@/shared/lib/cn`, css to `src/app/styles/index.css`; add the components listed in Interfaces with `npx shadcn@latest add <names> --yes`. Then adapt generated files: import paths must satisfy the boundaries rule (shared/ui imports only `@/shared/lib`).
- [ ] **Step 3:** Write failing test `theme.test.ts` in `src/shared/config`: `applyTheme('dark')` sets `document.documentElement.classList.contains('dark')` true and `localStorage['gamayun.theme'] === 'dark'`; `readTheme()` returns `'light'` when storage empty and `prefers-color-scheme` is light, `'dark'` when stored. Run `npx vitest run src/shared/config` → FAIL.
- [ ] **Step 4:** Implement `applyTheme(theme: Theme): void`, `readTheme(): Theme` (`type Theme = 'light' | 'dark'`) in `src/shared/config/theme.ts` + `index.ts`. Run test → PASS.
- [ ] **Step 5:** `tokens.css`: define the design tokens above as CSS variables under `:root` (light, derived) and `.dark` (exact), map shadcn names (`--background=--bg`, `--card=--surface`, `--primary=--accent`, `--destructive=--bad`, `--border`, `--input=--field-border`, `--ring=--accent-line`, `--muted-foreground=--muted`) and register all tokens in Tailwind 4 `@theme inline` including subject colors `subject-math=--accent, subject-spelling=--violet, subject-copybook=--teal, subject-retell=--pink, subject-drawing=--orange`. Load Onest / JetBrains Mono / Marck Script via `@fontsource` packages (Cyrillic subsets).
- [ ] **Step 6:** Copy Ares `eslint.config.mjs`, keep boundaries layers `app,pages,widgets,features,entities,shared` and COLOR_SELECTORS, add `src/app/styles/**` to the color-rule ignore list, remove legacy blocks. Add `vite.config.ts` with react+tailwind plugins, alias, proxy `/api`, vitest block (jsdom, setup `src/shared/testing/setup.ts`). Run `npm run typecheck && npm run lint && npm test` → PASS (empty app OK).

### Task 2: Design reference extraction (dev aid)

**Files:** Create `tools/extract-design.mjs`; output (git-ignored) `docs/design/page-{0..5}.html`.

- [ ] **Step 1:** Script reads `Гамаюн — веб-панель.html`, parses `__bundler/manifest` + `__bundler/template`, gunzips each page (base64 → gzip), then repeats on the inner `__bundler/template`, strips `@font-face` and base64 data, writes the 6 pages (order: Неделя, Проверка, План, Задачники, Семья, Прогресс — note the file order puts Семья before Прогресс). Run `node tools/extract-design.mjs`; expected: 6 files > 15 KB each.
- [ ] **Step 2:** Implementers of Tasks 8–13 read their page file as the visual spec (layout, copy text, chips, spacing). Russian copy from the design is reused as `ru.ts` values.

### Task 3: Shared API layer

**Files:**
- Create: `src/shared/api/{http-client.ts,errors.ts,token-storage.ts,result.ts,index.ts,generated/schema.d.ts}`, `src/shared/platform/token-storage.ts`, `src/shared/testing/{server.ts,setup.ts,query-wrapper.tsx,handlers.ts}`
- Test: `src/shared/api/http-client.test.ts`

**Interfaces:**
- Produces:
  - `class ApiError extends Error { status: number; code?: string; detail?: unknown }`
  - `interface TokenPair { access: string; refresh: string | null }`; `tokenStorage: { get(): TokenPair | null; set(p: TokenPair): void; clear(): void }`
  - `createHttpClient(opts: { baseUrl: string; storage: typeof tokenStorage; onSessionExpired: () => void }): HttpClient`
  - `HttpClient.request<T>(method: 'GET'|'POST'|'PUT'|'PATCH'|'DELETE', path: string, opts?: { query?: Record<string, string|number|boolean|undefined|null|string[]>; body?: unknown; form?: FormData; signal?: AbortSignal }): Promise<T>` — throws `ApiError`; 204 → `undefined as T`; adds Bearer; on 401 does ONE shared refresh via `POST /v1/auth/refresh` and retries once; refresh failure → `storage.clear()`, `onSessionExpired()`, rethrow `ApiError(401)`.
  - `configureApi(client: HttpClient): void`, `api: HttpClient` (module singleton delegating to configured client).
  - Types: `export type { components, paths } from './generated/schema'`; helper aliases in `src/shared/api/types.ts`: `type Schema<K extends keyof components['schemas']> = components['schemas'][K]`.

- [ ] **Step 1:** Run `npm run api:types`; expect `generated/schema.d.ts` created and `tsc` clean.
- [ ] **Step 2:** Write failing tests (msw): (a) attaches Bearer; (b) 401 then refresh success retries original once and updates storage; (c) two concurrent 401s trigger exactly one `/auth/refresh` call; (d) refresh 401 → storage cleared, `onSessionExpired` called once, original rejects `ApiError{status:401}`; (e) `query` arrays serialise as repeated params, undefined/null omitted; (f) non-2xx JSON `{detail:'x'}` → `ApiError.detail === 'x'`; (g) network failure rejects with `ApiError{status:0}`. Run → FAIL.
- [ ] **Step 3:** Implement per Interfaces (port Ares `shared/api/http-client.ts` single-flight refresh). Run → PASS.

### Task 4: i18n, app providers, router skeleton

**Files:**
- Create: `src/shared/i18n/{index.ts,locales/ru.ts}`, `src/app/{index.tsx,providers.tsx,router.tsx,event-bridge.tsx,platform/configure-api.ts}`, `src/shared/model/{store.ts,index.ts}`, `src/shared/lib/event-bus.ts` (port from Ares)
- Test: `src/app/app.smoke.test.tsx`, `src/shared/i18n/i18n.test.ts`

**Interfaces:**
- Produces: `initI18n(): i18n` (lng `ru`, fallback `ru`, resources `{ru:{translation}}` so a second locale is a new file + one registry line); `ru` is a nested object namespaced `common, nav, auth, week, review, plan, books, progress, family, errors`; `sessionAtom: Atom<'unknown'|'anonymous'|'authenticated'>`, `themeAtom`, `selectedChildIdAtom: Atom<string|null>` (persisted in localStorage `gamayun.child`); route table in `router.tsx`: `/login`, `/register`, `/forgot-password`, authenticated shell routes `/` (→ redirect `/week`), `/week`, `/review`, `/plan`, `/books`, `/books/:bookId`, `/progress`, `/family`, `*` not-found; `ProtectedRoute` redirects anonymous to `/login?next=…`.

- [ ] **Step 1:** Failing tests: `t('nav.week') === 'Неделя'`; rendering `<App/>` at `/week` while anonymous lands on `/login`. Run → FAIL.
- [ ] **Step 2:** Implement providers (Jotai, QueryClient with `retry: 1`, `refetchOnWindowFocus: false`, router, sonner Toaster, EventBridge turning `toast` events into sonner), entry `index.tsx` rendering into `#root` (React 19 `createRoot`). Run → PASS.

### Task 5: Entities — session, family, child

**Files:** `src/entities/session/*`, `src/entities/family/*`, `src/entities/child/*` (each `api/`, `model/`, `index.ts`)

**Interfaces (Produces):**
- session: `useMe(): UseQueryResult<Schema<'MeRead'>>` (`GET /v1/me`), `useUpdateMe()`, `useCreateTelegramLink()` (`POST /v1/me/telegram-link`), `login(body: Schema<'LoginRequest'>): Promise<void>` (stores tokens, sets `sessionAtom`), `register(body: Schema<'UserCreate'>): Promise<void>` (`POST /v1/users/register` then login), `logout(): void`, `can(role: Role, action: 'family:manage'|'invite'|'content:manage'|'week:edit'|'review'): boolean` implementing the permission table of technical_description §4.
- family: `useFamily()`, `useUpdateFamily()`, `useFamilyUsers()`, `useUpdateFamilyUser()`, `useDeleteFamilyUser()`, `useInvites()`, `useCreateInvite()` (returns `InviteCreatedRead`), `useRevokeInvite()`.
- child: `useChildren(): { data: Schema<'FamilyUserRead'>[] }` (family users with `role==='child'`), `useCreateChild()`, `useUpdateChild()` (returns `ChildProfileRead`), `useSelectedChild(): { child, setChildId }` (falls back to first child; `null` when none), query key factory `childKeys`.

- [ ] **Step 1:** Failing tests with msw: `useChildren` filters only child role; `can('parent','family:manage') === false`, `can('owner','family:manage') === true`; `useSelectedChild` returns `null` when no children; logout clears tokens and sets anonymous. Run → FAIL.
- [ ] **Step 2:** Implement over `api.request`. Run → PASS.

### Task 6: Auth pages and App shell

**Files:** `src/pages/{login,register,forgot-password,not-found}/*`, `src/features/auth/ui/{login-form,register-form}.tsx`, `src/widgets/app-shell/ui/{app-shell,sidebar,child-switcher,theme-toggle,user-menu}.tsx`, `src/widgets/empty-state/ui/no-child.tsx`

**Interfaces:** `AppShell` renders `<Outlet/>` inside the design's shell; `NoChild` component (props: none) links to `/family`; each page folder exports its page from `index.ts` (`LoginPage`, `RegisterPage`, `ForgotPasswordPage`, `NotFoundPage`).

- [ ] **Step 1:** Failing tests: login form shows server error `detail` on 401 and navigates to `next` param on success; register form with optional «код приглашения» sends `invite_code` only when filled and validates email, password ≥ 8 (zod); sidebar nav highlights the active route; review badge shows count from `useReviewQueue` (stub until Task 9; implement the hook there and import then); theme toggle flips `.dark`. Run → FAIL.
- [ ] **Step 2:** Implement using shadcn Card/Input/Button/Label, react-hook-form + zod, visual per `docs/design/page-0.html` nav block. Run → PASS. Review Focus: «семья без детей» — `NoChild` rendered by every child-scoped page when `useSelectedChild().child === null`; test it in Task 8.

### Task 7: Entities — subjects, exercises, books, plan, week, review, progress (API hooks)

**Files:** `src/entities/{subject,exercise,book,plan,week,review,progress}/{api,model,ui,index.ts}`

**Interfaces (Produces, all over `api.request`, keys via per-entity factories):**
- subject: `useSubjects()` (`GET /v1/subjects`); `subjectMeta(code): { label: string; colorClass: string }` mapping `math,spelling,copybook,retelling,drawing` (confirm codes from `GET /subjects` seed in `backend/app/db/sql/seed.py`) to subject-* token classes; unknown codes fall back to neutral.
- exercise: `useExercises(filters: { book?, status?, subject?, task_type?, grade?, track?, language?, q? })`, `useUpdateExercise()`, `useDeleteExercise()`, `useBulkApprove()`, `useCreateVariant()`, `useExerciseTranslations(id)`, `useTranslateExercise()`; `ExerciseCard({exercise, compact?})` renders `body` by task type (text, answer/hints collapsible).
- book: `useBooks({scope,grade,track,language})`, `useBook(id)`, `useBookPage(id, pageNo)`, `useUploadBook()` (multipart `form`: file, grade, track, language, subject, title? — confirm fields in `docs/openapi.json` `Body_upload_book`), `useUpdateBook()`, `useDeleteBook()`, `useTranslateBook()`; books in `uploaded|importing` poll every 5s.
- plan: `usePlan(childId)`, `useSetPlan(childId)`.
- week: `useWeeks(childId, from?)`, `useWeek(id)`, `useBuildDraft(childId)`, `useRegenerateWeek()`, `useApproveWeek()` (`send_at?`), `useRescheduleWeek()`, `useUnscheduleWeek()`, `useAddAssignment()`, `useRegenerateAssignment()` (body `Wish`), `useUpdateAssignment()`, `useRemoveAssignment()`; all mutations invalidate `weekKeys.detail`.
- review: `useReviewQueue(childId?)`, `useConfirmAi()`, `useSetResult()` (`ResultInput`), `useSubmission(id)`; `fileUrl(key|url): string` resolving `/api/v1/files/{key}` (backend returns signed links; do not add the token).
- progress: `useProgress(childId)`.

- [ ] **Step 1:** Failing msw tests per entity for the non-trivial behavior only: query-key invalidation after `useApproveWeek`; `useBooks` polling stops once status is `ready`/`failed`; `useUploadBook` sends multipart without a JSON content-type header; `useReviewQueue` returns `[]` on empty. Run → FAIL.
- [ ] **Step 2:** Implement; run → PASS. Check every path against `docs/openapi.json` (typing fails the build if wrong).

### Task 8: Page «Неделя»

**Files:** `src/pages/week/ui/week-page.tsx`, `src/widgets/week-board/ui/*`, `src/features/week-actions/ui/{regenerate-dialog,approve-dialog,assignment-actions}.tsx`

**Interfaces:** Consumes Tasks 5, 7. Produces `WeekPage`; week navigator (prev/next by `starts_on`, week starts Monday); header with status chip (`draft` warn, `scheduled/sent` ok, `closed` subtle); subject summary cards (count per subject, carried count, languages) computed from `WeekRead.assignments`; assignment rows grouped by subject with `carried` mark, `locked` toggle, «Заменить» (dialog with optional wish note and «полегче/сложнее» via `level_delta`), «Редактировать» (text/answer edit via `PATCH /assignments/{id}` `exercise`), «Удалить»; actions «Перегенерировать всё», «Добавить из базы» (exercise picker dialog using `useExercises({status:'approved'})`), «Утвердить и отправить» (dialog: now or `send_at` datetime) and «Отменить отправку» when `scheduled`. When no week for the date → «Собрать черновик» (`useBuildDraft`). `shortfalls` shown as a warning banner listing `subject/task type: не хватает N`.

- [ ] **Step 1:** Failing tests (msw): renders summary counts from a fixture week; carried assignment shows «перенесена»; week with `shortfalls` shows banner; empty week shows empty state; no child → `NoChild`; approve calls `POST /weeks/{id}/approve` with `send_at` when scheduled; mutation error surfaces toast and keeps UI. Run → FAIL.
- [ ] **Step 2:** Implement against `docs/design/page-0.html`. Run → PASS.

### Task 9: Page «Проверка»

**Files:** `src/pages/review/ui/review-page.tsx`, `src/widgets/review-queue/ui/*`, `src/features/review-verdict/ui/*`

**Interfaces:** `ReviewPage`: list from `useReviewQueue()`; each item shows child, subject chip, exercise (`ExerciseCard`) next to submitted photos (`file_urls`, click → lightbox dialog) or audio + `transcript` for voice, reference answer (`exercise.answer`), AI verdict (`ai.result`, `confidence`, `comment`), buttons «Верно» → `useSetResult({result:'correct'|'incorrect', grade?, comment?})`, grade selector `excellent|good|again` for copybook/drawing, comment textarea; «Подтвердить всё, что проверил ИИ» → `useConfirmAi({ids})` for items with `ai` and `!needs_attention`. Items with `needs_attention` sorted first and flagged.

- [ ] **Step 1:** Failing tests: items with `needs_attention` come first; confirm-ai sends only ids of AI-judged non-attention items; setting a verdict removes the item (query invalidated); empty queue state; photo failure shows placeholder. Run → FAIL.
- [ ] **Step 2:** Implement per `docs/design/page-1.html`; run → PASS.

### Task 10: Page «План»

**Files:** `src/pages/plan/ui/plan-page.tsx`, `src/widgets/plan-editor/ui/*`, `src/features/child-settings/ui/child-settings-form.tsx`

**Interfaces:** `PlanPage`: form bound to `PlanDTO` → `PlanUpdate`: `weekly_total` (number), per-subject `percent` rows (`SubjectShareDTO`: percent, grade, `olympiad_percent`, `task_types` shares, `languages` shares), «использовать сгенерированные» switch, excluded books multi-select (from `useBooks`), live preview table of `cells` (quota per subject/task type). Client validation: subject percents sum to 100 and each nested share list sums to 100 when non-empty, otherwise the submit button is disabled with the delta shown. Second card: child schedule (`ChildProfileUpdate`: draft/send weekday+time, reminders list, grade, language) saved via `useUpdateChild`.

- [ ] **Step 1:** Failing tests: sum ≠ 100 disables save and shows «Сумма 95%»; valid form PUTs `PlanUpdate` exactly; server 422 maps to a field error message; reminders can be added/removed. Run → FAIL.
- [ ] **Step 2:** Implement per `docs/design/page-2.html`; run → PASS.

### Task 11: Page «Задачники и база»

**Files:** `src/pages/books/ui/{books-page,book-page}.tsx`, `src/widgets/{book-list,book-reader,exercise-queue}/ui/*`, `src/features/book-upload/ui/upload-dialog.tsx`

**Interfaces:** Tabs: «Задачники» (list with scope filter family/public/all, grade/track/language filters, status badge with import progress, upload dialog with file drop, delete, visibility toggle, «Перевести»), «База задач» (filters per `useExercises`, search `q`, candidate queue with select-all + «Утвердить выбранные» via `useBulkApprove`, inline edit via `useUpdateExercise`, reject via status update, «Создать вариацию», translations drawer). `/books/:bookId` reader: page navigator (`useBookPage`), page image (`image_url`), extracted exercises beside it with approve/reject.

- [ ] **Step 1:** Failing tests: upload sends multipart with chosen metadata and closes on success; `importing` book shows a status chip and polls; bulk approve sends selected ids only; failed import shows error state with delete action; reader clamps page to `[1, pages_count]`. Run → FAIL.
- [ ] **Step 2:** Implement per `docs/design/page-3.html`; run → PASS.

### Task 12: Page «Семья»

**Files:** `src/pages/family/ui/family-page.tsx`, `src/widgets/{family-members,invites-panel}/ui/*`, `src/features/{invite-create,add-child}/ui/*`

**Interfaces:** Family card (name, timezone edit, owner only), members table (role, active; owner can change role/deactivate/remove via `useUpdateFamilyUser`/`useDeleteFamilyUser` with `ConfirmDialog`), children section with «Добавить ребёнка» (`ChildCreate{first_name,last_name,grade}`) and per-child «Пригласить в бота», invites list (status: active / used / expired / revoked computed from `expires_at,used_at,revoked_at`; revoke button), invite creation dialog (`InviteCreate{role, child_user_id?}`) showing the code formatted `XXXX-XXXX`, `deep_link` with copy button and QR from `qr_png_base64`; «Привязать мой Telegram» via `useCreateTelegramLink`; notification toggles (`notify_submissions`, `notify_weekly`) via `useUpdateMe`.

- [ ] **Step 1:** Failing tests: parent (non-owner) sees no role/remove controls (`can`); 403 on update shows message; invite code is displayed formatted and QR uses `data:image/png;base64,`; expired invite is labelled and not revocable; add-child form validates required names. Run → FAIL.
- [ ] **Step 2:** Implement per `docs/design/page-4.html`; run → PASS.

### Task 13: Page «Прогресс»

**Files:** `src/pages/progress/ui/progress-page.tsx`, `src/widgets/{topic-levels,error-topics,week-progress}/ui/*`

**Interfaces:** `ProgressPage`: week progress bar (`WeekProgressDTO`: done / not_done / checking / to_do / carried, total), topic levels grouped by subject (`TopicLevelDTO`: level, attempts, correct → accuracy %), common mistakes list (`ErrorTopicDTO`) sorted by `errors` desc. Charts built with plain SVG/div bars using subject tokens (no chart library; follow the `dataviz` skill for any chart styling decisions).

- [ ] **Step 1:** Failing tests: accuracy = correct/attempts and shows «—» when attempts = 0; `week: null` shows «Нет данных за неделю»; error topics sorted desc. Run → FAIL.
- [ ] **Step 2:** Implement per `docs/design/page-5.html`; run → PASS.

### Task 14: Delivery, docs, final verification

**Files:** `README.md`, `docs/architecture.md`, `Dockerfile` (multi-stage node build → nginx), `nginx/default.conf` (SPA fallback, `/api` proxy via `BACKEND_UPSTREAM` env), `.dockerignore`

- [ ] **Step 1:** Write README (scripts, env `VITE_API_BASE`, `VITE_BACKEND_URI`, how to regenerate `docs/openapi.json` and `schema.d.ts`) and `docs/architecture.md` (FSD layers, API layer, i18n how-to-add-a-locale, theming). Do NOT build images or run containers without asking the user (podman).
- [ ] **Step 2:** Run `npm run typecheck && npm run lint && npm test && npm run build`. Expected: all exit 0, `build/index.html` exists, no ESLint warnings.
- [ ] **Step 3:** Smoke in browser via the `run` skill against the real backend if the user has it up (ask first; do not start containers). Check all 6 screens in light and dark; report which screens were verified, plus the light-theme derivation and any backend gaps found (e.g. no endpoint to read a child's profile — `ChildProfileRead` is only returned by `PATCH /children/{id}`, so grade/language shown in the child switcher come from the plan/`PATCH` response).

---

## Self-review notes
- Spec coverage: auth/invite registration (T6), 6 screens (T8–T13), i18n-ready (T4), shadcn theming (T1), react-router (T4), real API with generated types (T3), Ares architecture (T1/T4/T14).
- Known risks: light theme tokens are derived; no `GET` for child profile; subject codes to confirm in seed; backend uses `/api` prefix and signed file links.
