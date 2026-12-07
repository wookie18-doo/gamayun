import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { sessionAtom } from '@/shared/model';
import {
  apiUrl, configureTestApi, createTestEnv, makeBook, makeChildProfile, makeChildUser, makePlan, server, SUBJECTS,
} from '@/shared/testing';
import { PlanPage } from '../index';

function mockApi() {
  server.use(
    http.get(apiUrl('/v1/me'), () => HttpResponse.json({ id: 'u1', first_name: 'Г', last_name: 'Н', role: 'owner' })),
    http.get(apiUrl('/v1/family/users'), () => HttpResponse.json([makeChildUser()])),
    http.get(apiUrl('/v1/subjects'), () => HttpResponse.json(SUBJECTS)),
    http.get(apiUrl('/v1/children/c1'), () => HttpResponse.json(makeChildProfile({ reminders: [{ weekday: 1, time: '17:30:00' }] }))),
    http.get(apiUrl('/v1/children/c1/plan'), () => HttpResponse.json(makePlan())),
    http.get(apiUrl('/v1/books'), () =>
      HttpResponse.json([makeBook(), makeBook({ id: 'b2', title: 'Публичный', visibility: 'public' })]),
    ),
  );
}

function renderPage() {
  configureTestApi();
  const env = createTestEnv('/plan');
  env.store.set(sessionAtom, 'authenticated');
  render(<PlanPage />, { wrapper: env.Wrapper });
}

describe('PlanPage', () => {
  it('disables saving and shows the delta when shares do not sum to 100', async () => {
    mockApi();
    renderPage();
    const share = await screen.findByLabelText('Доля: Математика');
    await userEvent.clear(share);
    await userEvent.type(share, '45');
    expect(screen.getByText('Сумма 95%')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Сохранить план' })).toBeDisabled();
  });

  it('PUTs the edited plan with unchanged parts intact', async () => {
    let body: unknown;
    mockApi();
    server.use(
      http.put(apiUrl('/v1/children/c1/plan'), async ({ request }) => {
        body = await request.json();
        return HttpResponse.json(makePlan({ weekly_total: 25 }));
      }),
    );
    renderPage();
    const total = await screen.findByLabelText('Задач в неделю');
    await userEvent.clear(total);
    await userEvent.type(total, '25');
    await userEvent.click(screen.getByRole('button', { name: 'Сохранить план' }));
    await waitFor(() =>
      expect(body).toEqual({
        weekly_total: 25,
        use_generated: true,
        excluded_book_ids: [],
        subjects: makePlan().subjects,
      }),
    );
  });

  it('excludes an unchecked book', async () => {
    let body: { excluded_book_ids?: string[] } = {};
    mockApi();
    server.use(
      http.put(apiUrl('/v1/children/c1/plan'), async ({ request }) => {
        body = (await request.json()) as typeof body;
        return HttpResponse.json(makePlan());
      }),
    );
    renderPage();
    await userEvent.click(await screen.findByRole('checkbox', { name: /Задачник 1/ }));
    await userEvent.click(screen.getByRole('button', { name: 'Сохранить план' }));
    await waitFor(() => expect(body.excluded_book_ids).toEqual(['b1']));
  });

  it('shows the server validation message', async () => {
    mockApi();
    server.use(http.put(apiUrl('/v1/children/c1/plan'), () => HttpResponse.json({ detail: 'Нет задач для предмета' }, { status: 422 })));
    renderPage();
    const total = await screen.findByLabelText('Задач в неделю');
    await userEvent.type(total, '1');
    await userEvent.click(screen.getByRole('button', { name: 'Сохранить план' }));
    expect(await screen.findByText('Нет задач для предмета')).toBeInTheDocument();
  });

  it('adds a reminder to the existing ones and patches only reminders', async () => {
    let body: unknown;
    mockApi();
    server.use(
      http.patch(apiUrl('/v1/children/c1'), async ({ request }) => {
        body = await request.json();
        return HttpResponse.json(makeChildProfile({ reminders: [{ weekday: 2, time: '17:00' }] }));
      }),
    );
    renderPage();
    const card = await screen.findByRole('region', { name: 'Расписание' });
    await within(card).findByText('Вт · 17:30');
    await userEvent.selectOptions(within(card).getByLabelText('День недели напоминания'), '2');
    await userEvent.type(within(card).getByLabelText('Время напоминания'), '17:00');
    await userEvent.click(within(card).getByRole('button', { name: 'Добавить' }));
    expect(within(card).getByText('Ср · 17:00')).toBeInTheDocument();
    await userEvent.click(within(card).getByRole('button', { name: 'Сохранить расписание' }));
    await waitFor(() =>
      expect(body).toEqual({ reminders: [{ weekday: 1, time: '17:30:00' }, { weekday: 2, time: '17:00' }] }),
    );
    await userEvent.click(within(card).getByRole('button', { name: 'Убрать напоминание Ср · 17:00' }));
    expect(within(card).queryByText('Ср · 17:00')).not.toBeInTheDocument();
  });

  it('prefills the schedule from the profile and patches only what changed', async () => {
    let body: unknown;
    mockApi();
    server.use(
      http.patch(apiUrl('/v1/children/c1'), async ({ request }) => {
        body = await request.json();
        return HttpResponse.json(makeChildProfile({ send_time: '11:00:00' }));
      }),
    );
    renderPage();
    const card = await screen.findByRole('region', { name: 'Расписание' });
    await waitFor(() => expect(within(card).getByLabelText('Класс ребёнка')).toHaveValue('g2'));
    expect(within(card).getByLabelText('Язык ребёнка')).toHaveValue('ru');
    expect(within(card).getByLabelText('Собирать черновик: День недели')).toHaveValue('4');
    expect(within(card).getByLabelText('Собирать черновик: Время')).toHaveValue('18:00');
    expect(within(card).getByText('Вт · 17:30')).toBeInTheDocument();
    fireEvent.change(within(card).getByLabelText('Отправлять ребёнку (по умолчанию): Время'), { target: { value: '11:00' } });
    await userEvent.click(within(card).getByRole('button', { name: 'Сохранить расписание' }));
    await waitFor(() => expect(body).toEqual({ send_time: '11:00' }));
  });

  it('lets an empty plan get its first subject and saves it at 100%', async () => {
    let body: unknown;
    mockApi();
    server.use(
      http.get(apiUrl('/v1/children/c1/plan'), () => HttpResponse.json(makePlan({ subjects: [], cells: [] }))),
      http.put(apiUrl('/v1/children/c1/plan'), async ({ request }) => {
        body = await request.json();
        return HttpResponse.json(makePlan({ subjects: [{ subject_code: 'math', percent: 100 }] }));
      }),
    );
    renderPage();
    expect(await screen.findByText(/План определяет, какие задания попадут в неделю/)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Сохранить план' })).toBeDisabled();
    await userEvent.selectOptions(await screen.findByLabelText('Добавить предмет'), 'math');
    const save = screen.getByRole('button', { name: 'Сохранить план' });
    expect(save).toBeEnabled();
    await userEvent.click(save);
    await waitFor(() =>
      expect(body).toEqual({ weekly_total: 20, use_generated: true, subjects: [{ subject_code: 'math', percent: 100 }], excluded_book_ids: [] }),
    );
  });

  it('returns to invalid when the last subject is removed, and reset restores the rows', async () => {
    mockApi();
    server.use(
      http.get(apiUrl('/v1/children/c1/plan'), () => HttpResponse.json(makePlan({ subjects: [{ subject_code: 'math', percent: 100 }] }))),
    );
    renderPage();
    await userEvent.click(await screen.findByRole('button', { name: 'Убрать: Математика' }));
    expect(screen.queryByLabelText('Доля: Математика')).not.toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Сохранить план' })).toBeDisabled();
    await userEvent.click(screen.getByRole('button', { name: 'Отменить изменения' }));
    expect(await screen.findByLabelText('Доля: Математика')).toHaveValue(100);
  });

  it('offers only subjects that are not in the plan and hides the control when none are left', async () => {
    mockApi();
    renderPage();
    const select = await screen.findByLabelText('Добавить предмет');
    expect(within(select).queryByRole('option', { name: 'Математика' })).not.toBeInTheDocument();
    await userEvent.selectOptions(select, 'copybook');
    expect(screen.queryByLabelText('Добавить предмет')).not.toBeInTheDocument();
  });

  it('adds a subject at 0% without touching the others, then splits equally on request', async () => {
    let body: { subjects: { subject_code: string; percent: number }[] } | undefined;
    mockApi();
    server.use(
      http.put(apiUrl('/v1/children/c1/plan'), async ({ request }) => {
        body = (await request.json()) as typeof body;
        return HttpResponse.json(makePlan());
      }),
    );
    renderPage();
    await userEvent.selectOptions(await screen.findByLabelText('Добавить предмет'), 'copybook');
    expect(screen.getByLabelText('Доля: Математика')).toHaveValue(50);
    expect(screen.getByLabelText('Доля: Прописи')).toHaveValue(0);
    await userEvent.click(screen.getByRole('button', { name: 'Распределить поровну' }));
    expect(screen.getByLabelText('Доля: Математика')).toHaveValue(34);
    await userEvent.click(screen.getByRole('button', { name: 'Сохранить план' }));
    await waitFor(() => expect(body?.subjects.map((item) => item.percent)).toEqual([34, 33, 33]));
  });
});
