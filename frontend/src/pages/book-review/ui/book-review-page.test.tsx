import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { Route, Routes } from 'react-router-dom';
import { sessionAtom } from '@/shared/model';
import { apiUrl, configureTestApi, createTestEnv, makeBook, makeExercise, server, SUBJECTS } from '@/shared/testing';
import { BookReviewPage } from '../index';

type Exercise = ReturnType<typeof makeExercise>;
type Kind = 'exercises' | 'theory' | null;

function candidate(id: string, n: string, over: Partial<Exercise> = {}) {
  return makeExercise({ id, status: 'candidate', number_in_book: n, body: { question: `Задача ${n}` }, ...over });
}

interface Setup {
  pages: Record<number, { kind: Kind; exercises: Exercise[] }>;
  role?: string;
}

function mockApi(setup: Setup) {
  const calls = { book: 0, approved: [] as string[][], rejected: [] as string[][] };
  const remaining = () => Object.values(setup.pages).flatMap((page) => page.exercises).filter((item) => item.status === 'candidate').length;
  const mark = (ids: string[], status: Exercise['status']) =>
    Object.values(setup.pages).forEach((page) => page.exercises.forEach((item) => ids.includes(item.id) && (item.status = status)));
  server.use(
    http.get(apiUrl('/v1/me'), () => HttpResponse.json({ id: 'u1', first_name: 'Г', last_name: 'Н', role: setup.role ?? 'owner' })),
    http.get(apiUrl('/v1/family/users'), () => HttpResponse.json([])),
    http.get(apiUrl('/v1/subjects'), () => HttpResponse.json(SUBJECTS)),
    http.get(apiUrl('/v1/books/b1'), () => {
      calls.book += 1;
      return HttpResponse.json(makeBook({ status: remaining() === 0 ? 'ready' : 'importing', pages_count: Object.keys(setup.pages).length }));
    }),
    http.get(apiUrl('/v1/books/b1/pages/:n'), ({ params }) => {
      const page = setup.pages[Number(params.n)];
      return HttpResponse.json({ book_id: 'b1', page_no: Number(params.n), image_url: 'http://files.test/p.png', text: null, ...page });
    }),
    http.post(apiUrl('/v1/exercises/bulk-approve'), async ({ request }) => {
      const ids = ((await request.json()) as { ids: string[] }).ids;
      calls.approved.push(ids);
      mark(ids, 'approved');
      return HttpResponse.json([]);
    }),
    http.post(apiUrl('/v1/exercises/reject'), async ({ request }) => {
      const ids = ((await request.json()) as { ids: string[] }).ids;
      calls.rejected.push(ids);
      mark(ids, 'rejected');
      return HttpResponse.json([]);
    }),
  );
  return calls;
}

function renderPage() {
  configureTestApi();
  const env = createTestEnv('/books/b1/review');
  env.store.set(sessionAtom, 'authenticated');
  render(
    <Routes>
      <Route path="/books/:bookId/review" element={<BookReviewPage />} />
      <Route path="/books/:bookId" element={<div>book page</div>} />
    </Routes>,
    { wrapper: env.Wrapper },
  );
}

describe('BookReviewPage', () => {
  it('lists the open page tasks and lowers the counter after an approval', async () => {
    const calls = mockApi({
      pages: { 1: { kind: 'exercises', exercises: [candidate('x1', '1'), candidate('x2', '2')] }, 2: { kind: 'exercises', exercises: [candidate('x3', '3')] } },
    });
    renderPage();
    expect(await screen.findByText('Задача 1')).toBeInTheDocument();
    expect(screen.getByText('Задача 2')).toBeInTheDocument();
    expect(await screen.findByText('осталось проверить: 3')).toBeInTheDocument();
    await userEvent.click(screen.getAllByRole('button', { name: 'Одобрить' })[0]);
    await waitFor(() => expect(calls.approved).toEqual([['x1']]));
    expect(await screen.findByText('осталось проверить: 2')).toBeInTheDocument();
  });

  it('rejects a task through the reject endpoint', async () => {
    const calls = mockApi({ pages: { 1: { kind: 'exercises', exercises: [candidate('x1', '1'), candidate('x2', '2')] } } });
    renderPage();
    await userEvent.click((await screen.findAllByRole('button', { name: 'Отклонить' }))[1]);
    await waitFor(() => expect(calls.rejected).toEqual([['x2']]));
    expect(await screen.findByText('осталось проверить: 1')).toBeInTheDocument();
  });

  it('offers to approve a rejected task and counts only candidates as remaining', async () => {
    const calls = mockApi({
      pages: { 1: { kind: 'exercises', exercises: [candidate('x1', '1'), candidate('x2', '2', { status: 'rejected' })] } },
    });
    renderPage();
    expect(await screen.findByText('осталось проверить: 1')).toBeInTheDocument();
    expect(screen.getByText('Отклонённые')).toBeInTheDocument();
    const rejected = screen.getByText('Задача 2').closest('div[class*="rounded-lg"]') as HTMLElement;
    await userEvent.click(within(rejected).getByRole('button', { name: 'Одобрить' }));
    await waitFor(() => expect(calls.approved).toEqual([['x2']]));
  });

  it('marks tasks that need an answer', async () => {
    mockApi({ pages: { 1: { kind: 'exercises', exercises: [candidate('x1', '1', { needs_answer: true })] } } });
    renderPage();
    expect(await screen.findByText('нет ответа')).toBeInTheDocument();
  });

  it('sends a value answer, clears the badge and makes the task approvable', async () => {
    let body: { answer?: Record<string, unknown> } | undefined;
    const setup = {
      pages: { 1: { kind: 'exercises' as Kind, exercises: [candidate('x1', '1', { needs_answer: true, answer: { needs_answer: true } })] } },
    };
    const calls = mockApi(setup);
    server.use(
      http.patch(apiUrl('/v1/exercises/x1'), async ({ request }) => {
        body = (await request.json()) as typeof body;
        Object.assign(setup.pages[1].exercises[0], { needs_answer: false, answer: { value: '42' } });
        return HttpResponse.json(setup.pages[1].exercises[0]);
      }),
    );
    renderPage();
    expect(await screen.findByText('нет ответа')).toBeInTheDocument();
    await userEvent.click(await screen.findByRole('button', { name: 'Редактировать задачу 1' }));
    await userEvent.type(within(await screen.findByRole('dialog')).getByLabelText('Ответ'), '42');
    await userEvent.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Сохранить' }));
    await waitFor(() => expect(body?.answer).toEqual({ value: '42' }));
    await waitFor(() => expect(screen.queryByText('нет ответа')).not.toBeInTheDocument());
    await userEvent.click(screen.getByRole('button', { name: 'Одобрить всё на странице' }));
    await waitFor(() => expect(calls.approved).toEqual([['x1']]));
  });

  it('approves a page but skips tasks that need an answer and says how many', async () => {
    const calls = mockApi({
      pages: { 1: { kind: 'exercises', exercises: [candidate('x1', '1'), candidate('x2', '2', { needs_answer: true })] } },
    });
    renderPage();
    await userEvent.click(await screen.findByRole('button', { name: 'Одобрить всё на странице' }));
    await waitFor(() => expect(calls.approved).toEqual([['x1']]));
    expect(await screen.findByText('Пропущено без ответа: 1')).toBeInTheDocument();
  });

  it('approves every candidate of the book behind a confirmation', async () => {
    const calls = mockApi({
      pages: {
        1: { kind: 'exercises', exercises: [candidate('x1', '1')] },
        2: { kind: 'exercises', exercises: [candidate('x2', '2'), candidate('x3', '3', { needs_answer: true })] },
      },
    });
    renderPage();
    await screen.findByText('осталось проверить: 3');
    await userEvent.click(screen.getByRole('button', { name: 'Одобрить все кандидаты' }));
    await userEvent.click(within(await screen.findByRole('dialog')).getByRole('button', { name: 'Одобрить все кандидаты' }));
    await waitFor(() => expect(calls.approved).toEqual([['x1', 'x2']]));
    expect(await screen.findByText('Пропущено без ответа: 1')).toBeInTheDocument();
  });

  it('refetches the book after the last candidate and shows the ready state', async () => {
    const calls = mockApi({ pages: { 1: { kind: 'exercises', exercises: [candidate('x1', '1')] } } });
    renderPage();
    await userEvent.click(await screen.findByRole('button', { name: 'Одобрить' }));
    expect(await screen.findByText('Все задания проверены')).toBeInTheDocument();
    expect(calls.book).toBeGreaterThan(1);
    expect(screen.getByRole('link', { name: 'К задачнику' })).toHaveAttribute('href', '/books/b1');
  });

  it('shows a skeleton for a page that is not recognized yet', async () => {
    mockApi({ pages: { 1: { kind: null, exercises: [] } } });
    renderPage();
    expect(await screen.findByText('Страница распознаётся…')).toBeInTheDocument();
    expect(screen.queryByText('На странице нет заданий')).not.toBeInTheDocument();
  });

  it('gives other roles a read-only state', async () => {
    mockApi({ role: 'child', pages: { 1: { kind: 'exercises', exercises: [candidate('x1', '1')] } } });
    renderPage();
    expect(await screen.findByText('Недостаточно прав для этого действия')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Одобрить' })).not.toBeInTheDocument();
  });
});
