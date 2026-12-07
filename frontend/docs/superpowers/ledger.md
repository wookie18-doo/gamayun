# Ledger — plan: docs/superpowers/plans/2026-12-02-gamayun-frontend.md
Mode: inline, no git (not a repo; user forbids git add/commit), no containers.
Pre-flight: T3 api -> T4/T5/T7 consume `api`; T5 entities -> T6/T8-13; T7 hooks -> T6 review badge. Consistent.
Ruling: commit steps skipped, workspace = this file — folder is not a git repo — none
Ruling: typescript pinned 5.9, eslint 9 — openapi-typescript/eslint plugins peer limits (same as Ares) — none
Ruling: shadcn-generated src/shared/ui exempt from interface-only/assertion lint — vendored code — none
Task 1: complete (tests: npx vitest run → theme 3/3; tsc, eslint clean)
Task 2: complete (6 files extracted: week, review, plan, books, family, progress — note index 4=family, 5=progress)
Ruling: react-router-dom v7 installed (plan said ^6) — API-compatible for BrowserRouter/Routes — none
Task 3: complete (tests: vitest src/shared/api → 8/8)
Task 4: complete (vitest all 15/15 incl. i18n 2, routing 2; tsc/eslint clean). Page stubs created for T6/T8-13 to replace.
Task 5: complete (entities session/family/child; vitest all 24/24; tsc/eslint clean). Ruling: api.tokens accessor + shared queryKeys.familyUsers added so entities stay independent — FSD forbids entity->entity imports — none
Task 7: complete (entities subject/exercise/book/plan/week/review/progress; vitest all 45/45; tsc/eslint clean). Ruling: dropped fileUrl helper — backend already returns signed URLs — none. Subject codes confirmed from seed: math,spelling,copybook,drawing,retelling
Task 6: complete (auth pages+forms, forgot password, AppShell with child switcher, review badge, theme toggle; vitest all 46/46; tsc/eslint clean). Ruling: child switcher shows first name only — no GET for child profile (grade/lang) in API — user told in plan
Ruling: Wish.task_type_id/topic_id omitted from replace dialog — API wants integer ids, SubjectRead exposes only codes — cost: no type/topic wish (note field still works)
Task 8: complete (Неделя: board, summary, row actions, replace/edit/remove/approve/add dialogs, build draft; vitest all pass)
Task 9: complete (Проверка: filter, queue, detail with photo/voice/AI, verdict panel, confirm-ai; vitest all pass). Ruling: auto check_mode → Верно/Неверно/переснять, parent_only/assisted → Сделано/Не сделано + grade — design shows only Сделано for math but plan says Верно/Неверно — none
Ruling: schedule card patches only filled fields; ChildProfileRead cached from PATCH (no GET in API) — cost: current schedule values not shown until first save (reported to user)
Task 10: complete (План: volume, shares w/ largest-remainder + validation, types/languages, books exclusion, schedule+reminders; vitest all pass)
Ruling: reject exercise = DELETE /exercises/{id} (no status-update endpoint); «Переводы» and «Прописи и рисунки» tabs from design folded: translations in a side sheet per exercise, drawing upload (POST /drawings) not built — plan lists only books+base — cost: drawing upload UI missing
Task 11: complete (Задачники и база: library, reader, bulk approve, upload, base with filters/variants/translations; vitest all pass)
Task 12: complete (Семья: members table w/ inline role/active/remove for owner, invites create+QR+list, add child, family settings dialog, notifications; vitest all 84 pass). Note: FamilyUserRead has no telegram_id/profile — Telegram and profile columns from design omitted
Task 13: complete (Прогресс: totals, topic levels with accuracy, weeks bars from weeks list, error topics; vitest pass)
Task 15: backend gaps integrated from refreshed openapi.json: GET /children/{id} (schedule prefill, diff-only PATCH, switcher caption), FamilyUserRead telegram_linked+profile, Wish task_type_code/topic_code (replace dialog pickers by assignment subject), POST /exercises/reject (replaces DELETE), WeekSummary carried/not_done (3-segment chart). Ruling: schedule form sends only fields that differ from the loaded profile — avoids rewriting unchanged times. Ruling: removed useDeleteExercise (no UI uses delete now). vitest 94/94, tsc+eslint clean

## Task 16 (docs/frontend_books_review_and_generation_task.md): book review page + generate by prompt
Ruling: BookRead has no pages_pending/candidates_count, so the counter and polling are derived from the page endpoint in entities/book useBookReview (one hook; switching later is one line)
Ruling: shared review row lives in features/exercise-edit (ExerciseReviewItem) and Pager in shared/ui, since widgets cannot import widgets
Ruling: ChildProfileRead has no track, so track prefill stays 'regular'
Task 16 part 1 (book review): done, vitest 107 pass. Ruling: list polls only books with pages_count===0 (uploaded/importing); importing with pages awaits review and is polled only on the review route while a page has kind null
Task 16: complete. Book review (/books/:id/review, widgets/book-review, features/exercise-edit ExerciseReviewItem, shared/ui Pager, entities/book useBookReview) + generate by prompt (/generate, features/exercise-generate, widgets/exercise-generator, entities/exercise useGenerateExercises). Ruling: generate results are replaced by each new batch (older ones stay in the candidate queue). Ruling: task types partition and geometry are hidden from the generator (backend rejects them). Ruling: nginx proxy_read_timeout 180s for the slow generate call. vitest 118/118, tsc+eslint clean, build ok. Final review: self-review (no reviewer dispatched)

## Task 17 (docs/frontend_plan_setup_task.md): add subjects to plan, week guard, localized plan errors
Ruling: a subject added to a non-empty plan starts at 0% (excluded) so the parent's numbers are not rewritten; the first subject starts at 100
Ruling: the week guard uses canEdit (week:edit) as the brief says, though the plan endpoint needs child:manage; parents hold both
Task 17: complete. A refused build (no-plan 422) shows the setup-plan state until plan cache changes (dataUpdatedAt), even if cached plan has subjects. Ruling: error table matches exact backend detail strings, marked interim. vitest 131/131, tsc+eslint clean, build ok. Final review: self-review

## Task 18 (docs/frontend_exercise_retype_task.md): retype exercise in edit dialog + shaped answers
Ruling: the dialog invalidates book keys itself (useInvalidateBooks) so the review badge clears wherever it opens
Ruling: non-retypable exercises (other subjects, partition, approved) keep the old text-only edit unchanged
Task 18: complete. entities/exercise/lib/exercise-shape.ts (types, rekeyBody, buildAnswer, validateAnswer, answerInputFrom, isRetypable); dialog split into TypedForm (candidate math, 5 types) and TextForm (old behaviour, now inline errors + book invalidation). Ruling: dialog errors are inline (role=alert) instead of toasts for both forms. Ruling: type labels come from the math catalog with the code as fallback. vitest 154/154, tsc+eslint clean, build ok. Final review: self-review
Task 19: edit dialog shows exercise images (media_urls) in both forms; replace/remove needs backend: brief in docs/backend_exercise_media_task.md. Ruling: no frontend replace UI built against a guessed contract. vitest 157/157, tsc+eslint clean
Task 20: complete. Live /api/openapi.json equals docs/openapi.json; new media endpoints wired: PUT/DELETE /exercises/{id}/media in the edit dialog (features/exercise-edit/ui/exercise-media.tsx). Ruling: media changes apply immediately (own requests), not on Save; after a replace the dialog saves to the returned id (private copy). Ruling: file names are not asserted in tests (jsdom drops them). vitest 163/163, tsc+eslint clean, build ok
Task 21: rejected exercises can be approved (base + review page, disabled while needs_answer), deleted (base, confirm), retyped and given new media (dialog/media allow rejected). useDeleteExercise restored. vitest 167/167, tsc+eslint clean, build ok
Task 22: several answers for expression/combinatorics/geometry (items, all must be given) + logic; numeric stays single. Fixture gets answer_media_urls (new backend field, no UI yet: /exercises/{id}/answer-media exists). vitest 174/174
Task 23: expression answers accepted as any string (no number check). Backend _NumbersAnswer still validates numbers for expression: free text 422s until backend relaxes it
Task 24: expression answer = one textarea string with line breaks (value), no list switch; stored items for expression are dropped with the hint. vitest all pass
Task 25: parent result endpoint only takes done/not_done: Верно->done, Неверно->not_done; retake (unreadable) button removed. Ruling: retake removed because no backend path for a parent
