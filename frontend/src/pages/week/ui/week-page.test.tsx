import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { onToast } from '@/shared/lib';
import type { ToastEvent } from '@/shared/lib';
import { sessionAtom } from '@/shared/model';
import {
  apiUrl, configureTestApi, createTestEnv, makeAssignment, makeChildUser, makeExercise, makePlan, makeWeek, server, SUBJECTS,
} from '@/shared/testing';
import { WeekPage } from '../index';

function mockApi(options: { children?: unknown[]; weeks?: unknown[]; week?: ReturnType<typeof makeWeek> } = {}) {
  const { children = [makeChildUser()], weeks, week } = options;
  server.use(
    http.get(apiUrl('/v1/me'), () => HttpResponse.json({ id: 'u1', first_name: 'Г', last_name: 'Н', role: 'owner' })),
    http.get(apiUrl('/v1/family/users'), () => HttpResponse.json(children)),
    http.get(apiUrl('/v1/subjects'), () => HttpResponse.json(SUBJECTS)),
    http.get(apiUrl('/v1/review-queue'), () => HttpResponse.json([])),
    http.get(apiUrl('/v1/children/c1/plan'), () => HttpResponse.json(makePlan())),
    http.get(apiUrl('/v1/children/c1/weeks'), () =>
      HttpResponse.json(weeks ?? (week ? [{ id: week.id, child_id: 'c1', starts_on: week.starts_on, status: week.status, send_at: null, total: 0, done: 0 }] : [])),
    ),
    ...(week ? [http.get(apiUrl(`/v1/weeks/${week.id}`), () => HttpResponse.json(week))] : []),
  );
}

function renderPage() {
  configureTestApi();
  const env = createTestEnv('/week?week=2026-12-07');
  env.store.set(sessionAtom, 'authenticated');
  render(<WeekPage />, { wrapper: env.Wrapper });
}

describe('WeekPage', () => {
  it('summarises assignments per subject and marks carried ones', async () => {
    mockApi({
      week: makeWeek({
        assignments: [
          makeAssignment({ id: 'a1', carried: true }),
          makeAssignment({ id: 'a2', position: 2, exercise: makeExercise({ id: 'e2', language: 'sl' }) }),
          makeAssignment({
            id: 'a3', position: 3, exercise: makeExercise({ id: 'e3', subject_code: 'spelling', task_type_code: 'anagram', body: { text: 'Л О Ш К А' } }),
          }),
        ],
      }),
    });
    renderPage();
    const summary = await screen.findByRole('region', { name: 'Сводка по предметам' });
    expect(within(summary).getByText('Математика').closest('div')?.parentElement).toHaveTextContent('2');
    expect(within(summary).getByText('1 перенесены', { exact: false })).toBeInTheDocument();
    expect(screen.getByText('перенесена')).toBeInTheDocument();
    expect(screen.getByText('Л О Ш К А')).toBeInTheDocument();
  });

  it('shows a banner listing shortfalls', async () => {
    mockApi({
      week: makeWeek({
        assignments: [makeAssignment()],
        shortfalls: [{ subject_code: 'math', task_type_code: 'numeric', missing: 3 }],
      }),
    });
    renderPage();
    expect(await screen.findByText('Не хватает задач в базе')).toBeInTheDocument();
    expect(screen.getByText('Математика · Числовой ответ: не хватает 3')).toBeInTheDocument();
  });

  it('explains an empty week', async () => {
    mockApi({ week: makeWeek() });
    renderPage();
    expect(await screen.findByText('В неделе пока нет заданий')).toBeInTheDocument();
  });

  it('shows the no-child state when the family has no children', async () => {
    mockApi({ children: [] });
    renderPage();
    expect(await screen.findByText('В семье пока нет ребёнка')).toBeInTheDocument();
  });

  it('offers to build a draft when the week does not exist', async () => {
    let body: unknown;
    mockApi({ weeks: [] });
    server.use(
      http.post(apiUrl('/v1/children/c1/weeks'), async ({ request }) => {
        body = await request.json();
        return HttpResponse.json(makeWeek());
      }),
    );
    renderPage();
    await userEvent.click(await screen.findByRole('button', { name: 'Собрать черновик' }));
    await waitFor(() => expect(body).toEqual({ starts_on: '2026-12-07' }));
  });

  it('approves later with a chosen send time', async () => {
    let body: unknown;
    mockApi({ week: makeWeek({ assignments: [makeAssignment()] }) });
    server.use(
      http.post(apiUrl('/v1/weeks/w1/approve'), async ({ request }) => {
        body = await request.json();
        return HttpResponse.json(makeWeek({ status: 'scheduled' }));
      }),
    );
    renderPage();
    await userEvent.click(await screen.findByRole('button', { name: 'Утвердить и отправить' }));
    const dialog = await screen.findByRole('dialog');
    await userEvent.click(within(dialog).getByRole('radio', { name: 'Отправить позже' }));
    await userEvent.type(within(dialog).getByLabelText('Время отправки'), '2026-12-07T08:00');
    await userEvent.click(within(dialog).getByRole('button', { name: 'Утвердить и отправить' }));
    await waitFor(() => expect(body).toEqual({ send_at: new Date('2026-12-07T08:00').toISOString() }));
  });

  it('approves immediately with an empty body', async () => {
    let body: unknown = 'unset';
    mockApi({ week: makeWeek({ assignments: [makeAssignment()] }) });
    server.use(
      http.post(apiUrl('/v1/weeks/w1/approve'), async ({ request }) => {
        body = await request.json();
        return HttpResponse.json(makeWeek({ status: 'sent' }));
      }),
    );
    renderPage();
    await userEvent.click(await screen.findByRole('button', { name: 'Утвердить и отправить' }));
    const dialog = await screen.findByRole('dialog');
    await userEvent.click(within(dialog).getByRole('button', { name: 'Утвердить и отправить' }));
    await waitFor(() => expect(body).toEqual({}));
  });

  it('toasts a failed action and keeps the list', async () => {
    const toasts: ToastEvent[] = [];
    const off = onToast((event) => toasts.push(event));
    mockApi({ week: makeWeek({ assignments: [makeAssignment()] }) });
    server.use(http.delete(apiUrl('/v1/assignments/a1'), () => HttpResponse.json({ detail: 'нельзя' }, { status: 409 })));
    renderPage();
    await userEvent.click(await screen.findByRole('button', { name: 'Удалить' }));
    await userEvent.click(within(await screen.findByRole('dialog')).getByRole('button', { name: 'Удалить' }));
    await waitFor(() => expect(toasts).toEqual([{ kind: 'error', message: 'нельзя' }]));
    expect(screen.getByText('Сколько будет 2+2?')).toBeInTheDocument();
    off();
  });

  it('sends a wish when replacing a task', async () => {
    let body: unknown;
    mockApi({ week: makeWeek({ assignments: [makeAssignment()] }) });
    server.use(
      http.post(apiUrl('/v1/assignments/a1/regenerate'), async ({ request }) => {
        body = await request.json();
        return HttpResponse.json(makeAssignment());
      }),
    );
    renderPage();
    await userEvent.click(await screen.findByRole('button', { name: 'Заменить' }));
    const dialog = await screen.findByRole('dialog');
    await userEvent.click(within(dialog).getByRole('button', { name: 'Потруднее' }));
    await userEvent.type(within(dialog).getByLabelText('Пожелание (уйдёт в промпт генерации)'), 'на перестановки');
    await userEvent.click(within(dialog).getByRole('button', { name: 'Подобрать' }));
    await waitFor(() => expect(body).toMatchObject({ level_delta: 1, note: 'на перестановки' }));
  });

  it('targets a task type and topic of the assignment subject by code', async () => {
    let body: unknown;
    mockApi({ week: makeWeek({ assignments: [makeAssignment()] }) });
    server.use(
      http.post(apiUrl('/v1/assignments/a1/regenerate'), async ({ request }) => {
        body = await request.json();
        return HttpResponse.json(makeAssignment());
      }),
    );
    renderPage();
    await userEvent.click(await screen.findByRole('button', { name: 'Заменить' }));
    const dialog = await screen.findByRole('dialog');
    await userEvent.selectOptions(within(dialog).getByLabelText('Тип задачи'), 'numeric');
    await userEvent.selectOptions(within(dialog).getByLabelText('Тема'), 'logic');
    await userEvent.click(within(dialog).getByRole('button', { name: 'Подобрать' }));
    await waitFor(() => expect(body).toMatchObject({ task_type_code: 'numeric', topic_code: 'logic' }));
    expect(body).not.toHaveProperty('task_type_id');
  });

  it('sends a child without a plan to the plan page instead of offering a build', async () => {
    mockApi();
    server.use(http.get(apiUrl('/v1/children/c1/plan'), () => HttpResponse.json(makePlan({ subjects: [], cells: [] }))));
    renderPage();
    expect(await screen.findByText('Сначала настройте план')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Открыть план' })).toHaveAttribute('href', '/plan');
    expect(screen.queryByRole('button', { name: 'Собрать черновик' })).not.toBeInTheDocument();
  });

  it('offers the build when the plan has subjects, and when the plan cannot be read', async () => {
    mockApi();
    renderPage();
    expect(await screen.findByRole('button', { name: 'Собрать черновик' })).toBeInTheDocument();
  });

  it('still offers the build when the plan request fails', async () => {
    mockApi();
    server.use(http.get(apiUrl('/v1/children/c1/plan'), () => HttpResponse.json({ detail: 'x' }, { status: 500 })));
    renderPage();
    expect(await screen.findByRole('button', { name: 'Собрать черновик' })).toBeInTheDocument();
  });

  it('shows a Russian message and the plan hint when the build fails for lack of a plan', async () => {
    const toasts: ToastEvent[] = [];
    const off = onToast((event) => toasts.push(event));
    mockApi();
    server.use(
      http.post(apiUrl('/v1/children/c1/weeks'), () =>
        HttpResponse.json({ detail: 'the plan of the child has no subjects' }, { status: 422 }),
      ),
    );
    renderPage();
    await userEvent.click(await screen.findByRole('button', { name: 'Собрать черновик' }));
    await waitFor(() =>
      expect(toasts).toEqual([{ kind: 'error', message: 'У ребёнка пока нет плана: добавьте предметы на странице «План»' }]),
    );
    expect(await screen.findByText('Сначала настройте план')).toBeInTheDocument();
    off();
  });
});
