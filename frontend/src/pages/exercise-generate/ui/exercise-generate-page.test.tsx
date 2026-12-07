import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { sessionAtom } from '@/shared/model';
import { apiUrl, configureTestApi, createTestEnv, makeChildUser, makeExercise, server, SUBJECTS } from '@/shared/testing';
import { ExerciseGeneratePage } from '../index';

function generated() {
  return [
    makeExercise({ id: 'g1', status: 'candidate', origin: 'generated', body: { question: 'Футбол: 12+15?' } }),
    makeExercise({ id: 'g2', status: 'candidate', origin: 'generated', body: { question: 'Футбол: 30-7?' } }),
  ];
}

function mockApi(role = 'owner', child = makeChildUser()) {
  server.use(
    http.get(apiUrl('/v1/me'), () => HttpResponse.json({ id: 'u1', first_name: 'Г', last_name: 'Н', role })),
    http.get(apiUrl('/v1/family/users'), () => HttpResponse.json([child])),
    http.get(apiUrl('/v1/subjects'), () => HttpResponse.json(SUBJECTS)),
  );
}

function renderPage() {
  configureTestApi();
  const env = createTestEnv('/generate');
  env.store.set(sessionAtom, 'authenticated');
  render(<ExerciseGeneratePage />, { wrapper: env.Wrapper });
}

async function fill(prompt: string) {
  await screen.findByRole('option', { name: 'Математика' });
  await userEvent.selectOptions(screen.getByLabelText('Предмет'), 'math');
  await userEvent.type(screen.getByLabelText('Запрос'), prompt);
}

describe('ExerciseGeneratePage', () => {
  it('validates subject, prompt and count before sending', async () => {
    let called = false;
    mockApi();
    server.use(http.post(apiUrl('/v1/exercises/generate'), () => ((called = true), HttpResponse.json([], { status: 201 }))));
    renderPage();
    await userEvent.click(await screen.findByRole('button', { name: 'Сгенерировать' }));
    expect(await screen.findByText('Выберите предмет')).toBeInTheDocument();
    expect(screen.getByText('Введите запрос')).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText('Количество'), { target: { value: '25' } });
    await userEvent.click(screen.getByRole('button', { name: 'Сгенерировать' }));
    expect(await screen.findByText('От 1 до 20')).toBeInTheDocument();
    expect(called).toBe(false);
  });

  it('offers only subjects the backend can generate', async () => {
    mockApi();
    renderPage();
    const subject = await screen.findByLabelText('Предмет');
    await waitFor(() => expect(within(subject).getByRole('option', { name: 'Математика' })).toBeInTheDocument());
    expect(within(subject).queryByRole('option', { name: 'Прописи' })).not.toBeInTheDocument();
  });

  it('prefills grade, language and track from the selected child', async () => {
    const child = makeChildUser();
    child.profile = { grade: 'g3', language: 'sl', weekly_total: 20 };
    mockApi('owner', child);
    renderPage();
    await waitFor(() => expect(screen.getByLabelText('Класс')).toHaveValue('g3'));
    expect(screen.getByLabelText('Язык')).toHaveValue('sl');
    expect(screen.getByLabelText('Трек')).toHaveValue('regular');
  });

  it('sends the request and renders the returned tasks with their actions', async () => {
    let body: unknown;
    mockApi();
    server.use(
      http.post(apiUrl('/v1/exercises/generate'), async ({ request }) => {
        body = await request.json();
        return HttpResponse.json(generated(), { status: 201 });
      }),
    );
    renderPage();
    await fill('Футбол');
    await userEvent.click(screen.getByRole('button', { name: 'Сгенерировать' }));
    expect(await screen.findByText('Футбол: 12+15?')).toBeInTheDocument();
    expect(screen.getByText('Футбол: 30-7?')).toBeInTheDocument();
    expect(body).toEqual({ subject_code: 'math', prompt: 'Футбол', count: 5, grade: 'g2', track: 'regular', level: 5, language: 'ru' });
    expect(screen.getAllByRole('button', { name: 'Одобрить' })).toHaveLength(2);
    expect(screen.getAllByRole('button', { name: 'Отклонить' })).toHaveLength(2);
    expect(screen.getByText(/ответы написала модель/)).toBeInTheDocument();
  });

  it('approves all results at once', async () => {
    let ids: unknown;
    mockApi();
    server.use(
      http.post(apiUrl('/v1/exercises/generate'), () => HttpResponse.json(generated(), { status: 201 })),
      http.post(apiUrl('/v1/exercises/bulk-approve'), async ({ request }) => {
        ids = ((await request.json()) as { ids: string[] }).ids;
        return HttpResponse.json([]);
      }),
    );
    renderPage();
    await fill('Футбол');
    await userEvent.click(screen.getByRole('button', { name: 'Сгенерировать' }));
    await userEvent.click(await screen.findByRole('button', { name: 'Одобрить все' }));
    await waitFor(() => expect(ids).toEqual(['g1', 'g2']));
    expect(await screen.findAllByText('Одобренные')).toHaveLength(2);
  });

  it('generates once more with the same form values', async () => {
    const bodies: unknown[] = [];
    mockApi();
    server.use(
      http.post(apiUrl('/v1/exercises/generate'), async ({ request }) => {
        bodies.push(await request.json());
        return HttpResponse.json(generated(), { status: 201 });
      }),
    );
    renderPage();
    await fill('Футбол');
    await userEvent.click(screen.getByRole('button', { name: 'Сгенерировать' }));
    await userEvent.click(await screen.findByRole('button', { name: 'Сгенерировать ещё' }));
    await waitFor(() => expect(bodies).toHaveLength(2));
    expect(bodies[1]).toEqual(bodies[0]);
  });

  it('asks to rewrite the request on 422 and keeps the values', async () => {
    mockApi();
    server.use(http.post(apiUrl('/v1/exercises/generate'), () => HttpResponse.json({ detail: 'Ничего подходящего не получилось' }, { status: 422 })));
    renderPage();
    await fill('Футбол');
    await userEvent.click(screen.getByRole('button', { name: 'Сгенерировать' }));
    expect(await screen.findByText(/Перепишите запрос/)).toBeInTheDocument();
    expect(screen.getByText(/Ничего подходящего не получилось/)).toBeInTheDocument();
    expect(screen.getByLabelText('Запрос')).toHaveValue('Футбол');
    expect(screen.getByLabelText('Предмет')).toHaveValue('math');
  });

  it('shows a retry message on 503 and keeps the values', async () => {
    mockApi();
    server.use(http.post(apiUrl('/v1/exercises/generate'), () => HttpResponse.json({ detail: 'llm down' }, { status: 503 })));
    renderPage();
    await fill('Футбол');
    await userEvent.click(screen.getByRole('button', { name: 'Сгенерировать' }));
    expect(await screen.findByText('Сервис генерации недоступен, попробуйте ещё раз')).toBeInTheDocument();
    expect(screen.getByLabelText('Запрос')).toHaveValue('Футбол');
  });

  it('disables the form while generating and warns that it takes a while', async () => {
    mockApi();
    server.use(
      http.post(apiUrl('/v1/exercises/generate'), async () => {
        await new Promise((resolve) => setTimeout(resolve, 150));
        return HttpResponse.json(generated(), { status: 201 });
      }),
    );
    renderPage();
    await fill('Футбол');
    await userEvent.click(screen.getByRole('button', { name: 'Сгенерировать' }));
    expect(await screen.findByText(/может занять около минуты/)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Сгенерировать' })).toBeDisabled();
    expect(screen.getByLabelText('Запрос')).toBeDisabled();
    await screen.findByText('Футбол: 12+15?');
  });

  it('counts prompt characters', async () => {
    mockApi();
    renderPage();
    await userEvent.type(await screen.findByLabelText('Запрос'), 'abc');
    expect(screen.getByText('3 / 4000')).toBeInTheDocument();
  });

  it('is closed to roles without content management', async () => {
    mockApi('child');
    renderPage();
    expect(await screen.findByText('Недостаточно прав для этого действия')).toBeInTheDocument();
    expect(screen.queryByLabelText('Запрос')).not.toBeInTheDocument();
  });
});
