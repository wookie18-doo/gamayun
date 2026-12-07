# Architecture

Feature-Sliced Design, same layout and lint rules as `ares_frontend`.

```
src/
  app/        providers, router, entry point, global styles
  pages/      one slice per route
  widgets/    large self-contained UI blocks
  features/   user actions with business value
  entities/   business entities: hooks over the API
  shared/     ui, api, lib, config, i18n, model, platform, testing
```

A module imports only from layers below it, never sideways inside a layer,
and only through a slice `index.ts`. `eslint-plugin-boundaries` enforces it.

## API layer

`shared/api` has a `HttpClient` with a single-flight token refresh: parallel
401s share one `POST /v1/auth/refresh`; a failed refresh clears the tokens and
flips `sessionAtom` to `anonymous`, which sends the router to `/login`.
Types come from `docs/openapi.json` (`Schema<'WeekRead'>`). Each entity owns
its endpoint functions and TanStack Query hooks; mutations invalidate their
entity key. Keys shared by several entities live in `shared/api/query-keys.ts`.

Errors: hooks throw `ApiError`; UI shows `errorMessage(error, fallback)` and
failed actions go through `reportError`, which publishes a toast on the event
bus (`shared/lib/event-bus.ts`, rendered by `app/event-bridge.tsx`).

## Shared review pieces

Widgets cannot import widgets, so what the book reader, the book review page
and the generator share sits lower: `features/exercise-edit` exports
`ExerciseReviewItem` (approve / reject / edit row) and `shared/ui` exports
`Pager`. `entities/book` `useBookReview` derives the review counter and the
polling decision from the page endpoint, because `BookRead` has no counters.

## Roles

`entities/session` `can(role, action)` mirrors the permission table of
`docs/technical_description.md` section 4. The backend remains the authority;
the UI only hides controls.

## i18n

All user-visible strings are keys in `shared/i18n/locales/ru.ts`, read with
`t('ns.key')`. To add a language: create `locales/<code>.ts` with the same
shape, register it in `LOCALES` in `shared/i18n/index.ts`, and call
`i18n.changeLanguage`. Only `ru` ships today.

## Theming

Tokens are CSS variables in `app/styles/tokens.css` (`:root` light, `.dark`
dark), mapped to shadcn names and extra tokens (`bg-ok-soft`,
`bg-subject-math`, ...) in `app/styles/index.css` via `@theme inline`. Raw hex
colours and Tailwind palette classes are rejected by ESLint outside those
files. The theme is stored in `localStorage` (`gamayun.theme`).

## Remaining gaps

- Drawing upload (`POST /v1/drawings`) has no UI yet, nor the "Переводы" and
  "Прописи и рисунки" tabs of the design.
- The deprecated integer `Wish.task_type_id` / `topic_id` are not used; the
  replace dialog sends `task_type_code` / `topic_code`.
