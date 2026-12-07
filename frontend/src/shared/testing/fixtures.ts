import type { Schema } from '@/shared/api';

export function makeExercise(overrides: Partial<Schema<'ExerciseRead'>> = {}): Schema<'ExerciseRead'> {
  return {
    id: 'e1', family_id: 'f1', book_id: null, book_page_id: null, number_in_book: null,
    subject_code: 'math', task_type_code: 'numeric', topic_code: null, grade: 'g2', track: 'regular', level: 3,
    language: 'ru', status: 'approved', origin: 'book', parent_exercise_id: null,
    body: { question: 'Сколько будет 2+2?' }, answer: { text: '4' }, solution: null, hints: [], needs_answer: false, media_urls: [],
    answer_media_urls: [],
    ...overrides,
  };
}

export function makeAssignment(overrides: Partial<Schema<'AssignmentRead'>> = {}): Schema<'AssignmentRead'> {
  const exercise = overrides.exercise ?? makeExercise();
  return {
    id: 'a1', week_id: 'w1', child_id: 'c1', position: 1, status: 'draft', locked: false, carried: false,
    carried_from_id: null, translated: false, subject_code: exercise.subject_code, task_type_code: exercise.task_type_code,
    ...overrides, exercise,
  };
}

export function makeWeek(overrides: Partial<Schema<'WeekRead'>> = {}): Schema<'WeekRead'> {
  return {
    id: 'w1', family_id: 'f1', child_id: 'c1', starts_on: '2026-12-07', status: 'draft', approved_by: null,
    approved_at: null, send_at: null, sent_at: null, closed_at: null, assignments: [], shortfalls: [],
    ...overrides,
  };
}

export function makeChildUser(id = 'c1', first = 'Тимур'): Schema<'FamilyUserRead'> {
  return {
    id, email: `${id}@x.y`, username: id, first_name: first, last_name: 'Н', role: 'child', is_active: true,
    telegram_linked: false, profile: { grade: 'g2', language: 'ru', weekly_total: 20 },
  };
}

export const SUBJECTS: Schema<'SubjectRead'>[] = [
  {
    code: 'math', name: 'Математика',
    task_types: [{ code: 'numeric', name: 'Числовой ответ', check_mode: 'auto', submission_kind: 'photo', translatable: true }],
    topics: [{ code: 'logic', name: 'Логика', parent_code: null }],
  },
  {
    code: 'spelling', name: 'Правописание',
    task_types: [{ code: 'anagram', name: 'Анаграмма', check_mode: 'auto', submission_kind: 'photo', translatable: false }],
    topics: [],
  },
  {
    code: 'copybook', name: 'Прописи',
    task_types: [{ code: 'letter', name: 'Буква', check_mode: 'parent_only', submission_kind: 'photo', translatable: false }],
    topics: [],
  },
];

export function makeReviewItem(overrides: Partial<Schema<'ReviewItemRead'>> = {}): Schema<'ReviewItemRead'> {
  return {
    assignment_id: 'a1', week_id: 'w1', child_id: 'c1', child_name: 'Тимур', subject_code: 'math', task_type_code: 'numeric',
    exercise: makeExercise(), submission_id: 's1', kind: 'photo', file_urls: ['http://files.test/p1.jpg'], transcript: null,
    ai: null, needs_attention: false, submitted_at: '2026-12-08T12:20:00Z',
    ...overrides,
  };
}

export function makeVerdict(overrides: Partial<Schema<'VerdictDTO'>> = {}): Schema<'VerdictDTO'> {
  return {
    id: 'v1', assignment_id: 'a1', submission_id: 's1', source: 'ai', result: 'correct', grade: null, confidence: 0.97,
    is_final: false, comment: 'Всё верно', details: {}, created_at: '2026-12-08T12:21:00Z',
    ...overrides,
  };
}

export function makePlan(overrides: Partial<Schema<'PlanDTO'>> = {}): Schema<'PlanDTO'> {
  return {
    child_id: 'c1', weekly_total: 20, use_generated: true, excluded_book_ids: [],
    subjects: [
      { subject_code: 'math', percent: 50, grade: 'g2' },
      { subject_code: 'spelling', percent: 50, grade: 'g2' },
    ],
    cells: [{ subject_code: 'math', task_type_code: 'numeric', quota: 10 }],
    ...overrides,
  };
}

export function makeBook(overrides: Partial<Schema<'BookRead'>> = {}): Schema<'BookRead'> {
  return {
    id: 'b1', family_id: 'f1', uploaded_by: 'u1', visibility: 'family', title: 'Задачник 1', author: null, subject_code: 'math',
    grade: 'g2', track: 'regular', language: 'ru', status: 'ready', pages_count: 40,
    ...overrides,
  };
}

export function makeBookPage(overrides: Partial<Schema<'BookPageRead'>> = {}): Schema<'BookPageRead'> {
  return {
    book_id: 'b1', page_no: 1, kind: 'exercises', image_url: 'http://files.test/p1.png', text: 'Текст страницы',
    exercises: [
      makeExercise({ id: 'x1', status: 'candidate', number_in_book: '47', body: { question: 'Задача сорок семь' } }),
      makeExercise({ id: 'x2', status: 'candidate', number_in_book: '48', body: { question: 'Задача сорок восемь' } }),
    ],
    ...overrides,
  };
}

export function makeFamilyUser(overrides: Partial<Schema<'FamilyUserRead'>> = {}): Schema<'FamilyUserRead'> {
  return {
    id: 'u1', email: 'g@x.y', username: 'grigorii', first_name: 'Григорий', last_name: 'Новиков', role: 'owner', is_active: true,
    telegram_linked: true, profile: null,
    ...overrides,
  };
}

export function makeInvite(overrides: Partial<Schema<'InviteRead'>> = {}): Schema<'InviteRead'> {
  return {
    id: 'i1', role: 'child', target_user_id: 'c1', expires_at: '2999-01-01T00:00:00Z', used_at: null, used_by: null,
    revoked_at: null, created_by: 'u1',
    ...overrides,
  };
}

export function makeChildProfile(overrides: Partial<Schema<'ChildProfileRead'>> = {}): Schema<'ChildProfileRead'> {
  return {
    user_id: 'c1', grade: 'g2', language: 'ru', weekly_total: 20, draft_weekday: 4, draft_time: '18:00:00',
    send_weekday: 6, send_time: '10:00:00', use_generated: true, reminders: [],
    ...overrides,
  };
}
