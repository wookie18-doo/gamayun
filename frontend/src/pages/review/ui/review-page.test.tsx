import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { sessionAtom } from '@/shared/model';
import {
  apiUrl, configureTestApi, createTestEnv, makeChildUser, makeExercise, makeReviewItem, makeVerdict, server, SUBJECTS,
} from '@/shared/testing';
import { ReviewPage } from '../index';

type Item = ReturnType<typeof makeReviewItem>;

function mockApi(queue: () => Item[]) {
  server.use(
    http.get(apiUrl('/v1/me'), () => HttpResponse.json({ id: 'u1', first_name: 'Г', last_name: 'Н', role: 'owner' })),
    http.get(apiUrl('/v1/family/users'), () => HttpResponse.json([makeChildUser()])),
    http.get(apiUrl('/v1/subjects'), () => HttpResponse.json(SUBJECTS)),
    http.get(apiUrl('/v1/review-queue'), () => HttpResponse.json(queue())),
  );
}

function renderPage() {
  configureTestApi();
  const env = createTestEnv('/review');
  env.store.set(sessionAtom, 'authenticated');
  render(<ReviewPage />, { wrapper: env.Wrapper });
}

const items = (): Item[] => [
  makeReviewItem({ assignment_id: 'a1', exercise: makeExercise({ id: 'e1', body: { question: 'Первая' } }), ai: makeVerdict({ confidence: 0.97 }) }),
  makeReviewItem({
    assignment_id: 'a2', exercise: makeExercise({ id: 'e2', body: { question: 'Вторая' } }), needs_attention: true,
    ai: makeVerdict({ assignment_id: 'a2', result: 'incorrect', confidence: 0.4 }),
  }),
  makeReviewItem({
    assignment_id: 'a3', subject_code: 'copybook', task_type_code: 'letter', exercise: makeExercise({ id: 'e3', subject_code: 'copybook', body: { text: 'ж' } }),
  }),
];

describe('ReviewPage', () => {
  it('lists items needing attention first', async () => {
    mockApi(items);
    renderPage();
    const queue = await screen.findByRole('region', { name: 'Очередь' });
    const titles = within(queue).getAllByRole('button').map((b) => b.textContent ?? '');
    expect(titles[0]).toContain('Вторая');
  });

  it('confirms only AI-judged items that do not need attention', async () => {
    let ids: unknown;
    mockApi(items);
    server.use(
      http.post(apiUrl('/v1/review/confirm-ai'), async ({ request }) => {
        ids = ((await request.json()) as { ids: string[] }).ids;
        return HttpResponse.json([]);
      }),
    );
    renderPage();
    await userEvent.click(await screen.findByRole('button', { name: 'Подтвердить ИИ для уверенных (1)' }));
    await waitFor(() => expect(ids).toEqual(['a1']));
  });

  it('sends a verdict with the comment and drops the item from the queue', async () => {
    let queue = items();
    let body: unknown;
    mockApi(() => queue);
    server.use(
      http.post(apiUrl('/v1/assignments/a2/result'), async ({ request }) => {
        body = await request.json();
        queue = queue.filter((i) => i.assignment_id !== 'a2');
        return HttpResponse.json({ assignment_id: 'a2', status: 'not_done', verdict: makeVerdict() });
      }),
    );
    renderPage();
    const detail = await screen.findByRole('region', { name: 'Разбор сдачи' });
    await userEvent.type(within(detail).getByLabelText(/Комментарий сыну/), 'Проверь умножение');
    await userEvent.click(within(detail).getByRole('button', { name: 'Неверно' }));
    await waitFor(() => expect(body).toEqual({ result: 'not_done', comment: 'Проверь умножение' }));
    await waitFor(() => expect(screen.queryByText('Вторая', { selector: 'span' })).not.toBeInTheDocument());
  });

  it('sends done when the parent confirms an auto-checked task as correct', async () => {
    let body: unknown;
    mockApi(() => items());
    server.use(
      http.post(apiUrl('/v1/assignments/a2/result'), async ({ request }) => {
        body = await request.json();
        return HttpResponse.json({ assignment_id: 'a2', status: 'done', verdict: makeVerdict() });
      }),
    );
    renderPage();
    const detail = await screen.findByRole('region', { name: 'Разбор сдачи' });
    await userEvent.click(within(detail).getByRole('button', { name: 'Верно' }));
    await waitFor(() => expect(body).toEqual({ result: 'done' }));
  });

  it('offers no retake button, since parents can only set done or not_done', async () => {
    mockApi(() => items());
    renderPage();
    const detail = await screen.findByRole('region', { name: 'Разбор сдачи' });
    expect(within(detail).queryByRole('button', { name: 'Попросить переснять' })).not.toBeInTheDocument();
  });

  it('asks parents to grade parent-checked tasks', async () => {
    let body: unknown;
    mockApi(() => [items()[2]]);
    server.use(
      http.post(apiUrl('/v1/assignments/a3/result'), async ({ request }) => {
        body = await request.json();
        return HttpResponse.json({ assignment_id: 'a3', status: 'done', verdict: makeVerdict() });
      }),
    );
    renderPage();
    const detail = await screen.findByRole('region', { name: 'Разбор сдачи' });
    await userEvent.click(within(detail).getByRole('button', { name: 'Хорошо' }));
    await userEvent.click(within(detail).getByRole('button', { name: 'Сделано' }));
    await waitFor(() => expect(body).toEqual({ result: 'done', grade: 'good' }));
  });

  it('shows an empty state when nothing waits', async () => {
    mockApi(() => []);
    renderPage();
    expect(await screen.findByText('Очередь пуста')).toBeInTheDocument();
  });

  it('shows a placeholder when a photo fails to load', async () => {
    mockApi(() => [items()[0]]);
    renderPage();
    const photo = await screen.findByAltText('Фото 1 из 1');
    fireEvent.error(photo);
    expect(await screen.findByText('Фото не загрузилось')).toBeInTheDocument();
  });

  it('filters the queue by subject', async () => {
    mockApi(items);
    renderPage();
    await userEvent.click(await screen.findByRole('button', { name: /Прописи · 1/ }));
    const queue = screen.getByRole('region', { name: 'Очередь' });
    expect(within(queue).getAllByRole('button')).toHaveLength(1);
  });
});
