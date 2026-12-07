import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { sessionAtom } from '@/shared/model';
import { apiUrl, configureTestApi, createTestEnv, makeExercise, server } from '@/shared/testing';
import { ExerciseEditDialog } from './exercise-edit-dialog';

const math = {
  code: 'math',
  name: 'Математика',
  topics: [],
  task_types: [
    ['numeric', 'Числовой ответ'], ['expression', 'Выражение'], ['combinatorics', 'Комбинаторика'],
    ['logic', 'Логическая задача'], ['geometry', 'Геометрия'], ['partition', 'Разрезание'],
  ].map(([code, name]) => ({ code, name, check_mode: 'auto', submission_kind: 'photo', translatable: false })),
};

type Body = Record<string, unknown>;

function setup(exercise = makeExercise({ id: 'x1', status: 'candidate', task_type_code: 'expression', body: { expression: 'Поставь знаки' }, answer: { needs_answer: true } })) {
  const calls: { body?: Body; closed: number } = { closed: 0 };
  server.use(
    http.get(apiUrl('/v1/subjects'), () => HttpResponse.json([math])),
    http.patch(apiUrl('/v1/exercises/x1'), async ({ request }) => {
      calls.body = (await request.json()) as Body;
      return HttpResponse.json({ ...exercise, answer: { text: 'ok' }, needs_answer: false });
    }),
  );
  configureTestApi();
  const env = createTestEnv('/');
  env.store.set(sessionAtom, 'authenticated');
  render(<ExerciseEditDialog exercise={exercise} onClose={() => (calls.closed += 1)} />, { wrapper: env.Wrapper });
  return calls;
}

async function pickType(name: string) {
  await screen.findByRole('option', { name });
  await userEvent.selectOptions(screen.getByLabelText('Тип задания'), name);
}

describe('ExerciseEditDialog retyping', () => {
  it('retypes an expression puzzle to logic with a rekeyed body and a text answer', async () => {
    const calls = setup();
    await pickType('Логическая задача');
    await userEvent.type(screen.getByLabelText('Ответ'), '1+2+3+4-5=5');
    await userEvent.click(screen.getByRole('button', { name: 'Сохранить' }));
    await waitFor(() => expect(calls.body).toBeDefined());
    expect(calls.body).toMatchObject({ task_type_code: 'logic', body: { question: 'Поставь знаки' }, answer: { text: '1+2+3+4-5=5' } });
    expect(calls.body?.body).not.toHaveProperty('expression');
    expect(JSON.stringify(calls.body)).not.toContain('needs_answer');
    await waitFor(() => expect(calls.closed).toBe(1));
  });

  it('sends a numeric answer as a value and no task type when the type is unchanged', async () => {
    const calls = setup(makeExercise({ id: 'x1', status: 'candidate', task_type_code: 'numeric', body: { question: 'Сколько?' }, answer: { needs_answer: true } }));
    await screen.findByRole('option', { name: 'Числовой ответ' });
    await userEvent.type(screen.getByLabelText('Ответ'), '92');
    await userEvent.click(screen.getByRole('button', { name: 'Сохранить' }));
    await waitFor(() => expect(calls.body).toBeDefined());
    expect(calls.body?.answer).toEqual({ value: '92' });
    expect(calls.body).not.toHaveProperty('task_type_code');
    expect(JSON.stringify(calls.body)).not.toContain('needs_answer');
  });

  it('sends no answer after a retype with an empty answer and says it will be needed later', async () => {
    const calls = setup();
    await pickType('Числовой ответ');
    expect(screen.getByText('Ответ нужно будет задать позже')).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Сохранить' }));
    await waitFor(() => expect(calls.body).toBeDefined());
    expect(calls.body).toMatchObject({ task_type_code: 'numeric', body: { question: 'Поставь знаки' } });
    expect(calls.body).not.toHaveProperty('answer');
  });

  it('validates the number and blocks saving', async () => {
    setup(makeExercise({ id: 'x1', status: 'candidate', task_type_code: 'numeric', body: { question: 'q' }, answer: null }));
    await screen.findByRole('option', { name: 'Числовой ответ' });
    await userEvent.type(screen.getByLabelText('Ответ'), 'abc');
    expect(await screen.findByText('Введите число: 12, -3,5 или 7/12')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Сохранить' })).toBeDisabled();
  });

  it('says when the stored answer does not fit the selected type', async () => {
    setup(makeExercise({ id: 'x1', status: 'candidate', task_type_code: 'logic', body: { question: 'q' }, answer: { text: 'да' } }));
    await pickType('Числовой ответ');
    expect(screen.getByText('Прежний ответ не подходит этому типу и убран')).toBeInTheDocument();
    expect(screen.getByLabelText('Ответ')).toHaveValue('');
  });

  it('sends several logic variants as items', async () => {
    const calls = setup(makeExercise({ id: 'x1', status: 'candidate', task_type_code: 'logic', body: { question: 'q' }, answer: null }));
    await screen.findByRole('option', { name: 'Логическая задача' });
    await userEvent.click(screen.getByRole('switch', { name: 'Несколько вариантов' }));
    await userEvent.type(screen.getByLabelText('Ответ'), 'a{enter}b');
    await userEvent.click(screen.getByRole('button', { name: 'Сохранить' }));
    await waitFor(() => expect(calls.body?.answer).toEqual({ items: ['a', 'b'] }));
  });
});

describe('ExerciseEditDialog expression answers', () => {
  it('uses a textarea, keeps line breaks and offers no list switch', async () => {
    const calls = setup();
    await screen.findByRole('option', { name: 'Выражение' });
    const field = screen.getByLabelText('Ответ');
    expect(field.tagName).toBe('TEXTAREA');
    expect(screen.queryByRole('switch', { name: 'Несколько вариантов' })).not.toBeInTheDocument();
    await userEvent.type(field, '1+2=3{enter}4-1=3');
    await userEvent.click(screen.getByRole('button', { name: 'Сохранить' }));
    await waitFor(() => expect(calls.body?.answer).toEqual({ value: '1+2=3\n4-1=3' }));
  });

  it('sends a free-form answer without a format check', async () => {
    const calls = setup();
    await screen.findByRole('option', { name: 'Выражение' });
    await userEvent.type(screen.getByLabelText('Ответ'), '1+2+3+4-5=5; 1-2-3+4+5=5');
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Сохранить' }));
    await waitFor(() => expect(calls.body?.answer).toEqual({ value: '1+2+3+4-5=5; 1-2-3+4+5=5' }));
  });
});

describe('ExerciseEditDialog several answers', () => {
  it('sends several combinatorics counts as integer items', async () => {
    const calls = setup(makeExercise({ id: 'x1', status: 'candidate', task_type_code: 'combinatorics', body: { question: 'q' }, answer: null }));
    await screen.findByRole('option', { name: 'Комбинаторика' });
    await userEvent.click(screen.getByRole('switch', { name: 'Несколько вариантов' }));
    await userEvent.type(screen.getByLabelText('Ответ'), '24{enter}6');
    await userEvent.click(screen.getByRole('button', { name: 'Сохранить' }));
    await waitFor(() => expect(calls.body?.answer).toEqual({ items: [24, 6] }));
  });

  it('blocks a decimal line for combinatorics', async () => {
    setup(makeExercise({ id: 'x1', status: 'candidate', task_type_code: 'combinatorics', body: { question: 'q' }, answer: null }));
    await screen.findByRole('option', { name: 'Комбинаторика' });
    await userEvent.click(screen.getByRole('switch', { name: 'Несколько вариантов' }));
    await userEvent.type(screen.getByLabelText('Ответ'), '2,5');
    expect(await screen.findByText('Введите целое неотрицательное число')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Сохранить' })).toBeDisabled();
  });

  it('prefills stored items and has no switch for a numeric task', async () => {
    setup(makeExercise({ id: 'x1', status: 'candidate', task_type_code: 'combinatorics', body: { question: 'q' }, answer: { items: [24, 6] } }));
    await screen.findByRole('option', { name: 'Комбинаторика' });
    expect(screen.getByLabelText('Ответ')).toHaveValue('24\n6');
    await userEvent.selectOptions(screen.getByLabelText('Тип задания'), 'Числовой ответ');
    expect(screen.queryByRole('switch', { name: 'Несколько вариантов' })).not.toBeInTheDocument();
  });
});

describe('ExerciseEditDialog image preview', () => {
  it.each([
    ['a retypable math task', { task_type_code: 'numeric', body: { question: 'q' } }],
    ['a text-only task', { subject_code: 'spelling', task_type_code: 'anagram', body: { word: 'q' } }],
  ] as const)('shows the images of %s', async (_name, overrides) => {
    setup(makeExercise({ id: 'x1', status: 'candidate', media_urls: ['http://files.test/a.png', 'http://files.test/b.png'], ...overrides }));
    const images = await screen.findAllByRole('img', { name: /Изображение задания/ });
    expect(images.map((img) => img.getAttribute('src'))).toEqual(['http://files.test/a.png', 'http://files.test/b.png']);
  });

  it('shows no preview for a task without images', async () => {
    setup();
    await screen.findByRole('button', { name: 'Сохранить' });
    expect(screen.queryByRole('img')).not.toBeInTheDocument();
  });
});

describe('ExerciseEditDialog media', () => {
  const withImage = () => makeExercise({ id: 'x1', status: 'candidate', task_type_code: 'numeric', body: { question: 'q' }, media_urls: ['http://files.test/old.png'] });

  it('uploads replacement pictures and shows them', async () => {
    let sizes: number[] = [];
    setup(withImage());
    server.use(
      http.put(apiUrl('/v1/exercises/x1/media'), async ({ request }) => {
        sizes = ((await request.formData()).getAll('files') as Blob[]).map((file) => file.size);
        return HttpResponse.json({ ...withImage(), media_urls: ['http://files.test/new.png'] });
      }),
    );
    const file = new File(['x'], 'scan.png', { type: 'image/png' });
    await userEvent.upload(await screen.findByLabelText('Заменить файл'), file);
    await waitFor(() => expect(sizes).toEqual([1]));
    await waitFor(() => expect(screen.getByRole('img', { name: /Изображение задания/ })).toHaveAttribute('src', 'http://files.test/new.png'));
  });

  it('removes the pictures', async () => {
    setup(withImage());
    server.use(http.delete(apiUrl('/v1/exercises/x1/media'), () => HttpResponse.json({ ...withImage(), media_urls: [] })));
    await userEvent.click(await screen.findByRole('button', { name: 'Убрать картинки' }));
    await waitFor(() => expect(screen.queryByRole('img')).not.toBeInTheDocument());
  });

  it('offers a file picker even when there is no picture yet, but not for an approved task', async () => {
    setup(makeExercise({ id: 'x1', status: 'candidate', task_type_code: 'numeric', body: { question: 'q' } }));
    expect(await screen.findByLabelText('Заменить файл')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Убрать картинки' })).not.toBeInTheDocument();
  });

  it('is not offered for an approved task', async () => {
    setup(makeExercise({ id: 'x1', status: 'approved', task_type_code: 'numeric', body: { question: 'q' }, media_urls: ['http://files.test/old.png'] }));
    await screen.findByRole('button', { name: 'Сохранить' });
    expect(screen.queryByLabelText('Заменить файл')).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Убрать картинки' })).not.toBeInTheDocument();
  });

  it('shows the server message and keeps the old picture on a 422', async () => {
    setup(withImage());
    server.use(http.put(apiUrl('/v1/exercises/x1/media'), () => HttpResponse.json({ detail: 'not an image' }, { status: 422 })));
    await userEvent.upload(await screen.findByLabelText('Заменить файл'), new File(['x'], 'a.png', { type: 'image/png' }));
    expect(await screen.findByText('not an image')).toBeInTheDocument();
    expect(screen.getByRole('img', { name: /Изображение задания/ })).toHaveAttribute('src', 'http://files.test/old.png');
  });

  it('saves to the private copy when the upload answers with another id', async () => {
    let copyBody: Body | undefined;
    setup(withImage());
    server.use(
      http.put(apiUrl('/v1/exercises/x1/media'), () => HttpResponse.json({ ...withImage(), id: 'x2', media_urls: ['http://files.test/copy.png'] })),
      http.patch(apiUrl('/v1/exercises/x2'), async ({ request }) => {
        copyBody = (await request.json()) as Body;
        return HttpResponse.json({ ...withImage(), id: 'x2' });
      }),
    );
    await userEvent.upload(await screen.findByLabelText('Заменить файл'), new File(['x'], 'a.png', { type: 'image/png' }));
    await screen.findByRole('img', { name: /Изображение задания/ });
    await waitFor(() => expect(screen.getByRole('img')).toHaveAttribute('src', 'http://files.test/copy.png'));
    await userEvent.click(screen.getByRole('button', { name: 'Сохранить' }));
    await waitFor(() => expect(copyBody).toBeDefined());
  });
});

describe('ExerciseEditDialog rejected tasks', () => {
  it('can be retyped and have their pictures changed', async () => {
    setup(makeExercise({ id: 'x1', status: 'rejected', task_type_code: 'expression', body: { expression: 'q' }, media_urls: ['http://files.test/a.png'] }));
    expect(await screen.findByLabelText('Тип задания')).toBeInTheDocument();
    expect(screen.getByLabelText('Заменить файл')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Убрать картинки' })).toBeInTheDocument();
  });
});

describe('ExerciseEditDialog type select visibility', () => {
  it.each([
    ['an approved exercise', { status: 'approved', task_type_code: 'expression', body: { expression: 'q' } }],
    ['a spelling exercise', { status: 'candidate', subject_code: 'spelling', task_type_code: 'anagram', body: { word: 'q' } }],
    ['partition', { status: 'candidate', task_type_code: 'partition', body: { question: 'q' } }],
  ] as const)('is hidden for %s', async (_name, overrides) => {
    setup(makeExercise({ id: 'x1', ...overrides }));
    await screen.findByRole('button', { name: 'Сохранить' });
    expect(screen.queryByLabelText('Тип задания')).not.toBeInTheDocument();
  });
});

describe('ExerciseEditDialog errors', () => {
  it.each([
    [409, { detail: 'only a candidate can change its task type' }, 'Одобренное задание нельзя перевести в другой тип'],
    [422, { detail: 'body or answer does not fit the task type' }, 'body or answer does not fit the task type'],
  ])('keeps the dialog open and the values on %s', async (status, payload, message) => {
    const calls = setup();
    server.use(http.patch(apiUrl('/v1/exercises/x1'), () => HttpResponse.json(payload, { status })));
    await pickType('Логическая задача');
    await userEvent.type(screen.getByLabelText('Ответ'), 'да');
    await userEvent.click(screen.getByRole('button', { name: 'Сохранить' }));
    expect(await screen.findByText(message)).toBeInTheDocument();
    expect(calls.closed).toBe(0);
    expect(screen.getByLabelText('Ответ')).toHaveValue('да');
    expect(screen.getByLabelText('Тип задания')).toHaveValue('logic');
  });
});
