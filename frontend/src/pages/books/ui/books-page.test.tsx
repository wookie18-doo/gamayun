import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { Route, Routes } from 'react-router-dom';
import { sessionAtom } from '@/shared/model';
import {
  apiUrl, configureTestApi, createTestEnv, makeBook, makeBookPage, makeChildUser, makeExercise, server, SUBJECTS,
} from '@/shared/testing';
import { BooksPage } from '../index';

type Book = ReturnType<typeof makeBook>;

function mockApi(books: Book[], extra: Parameters<typeof server.use> = []) {
  server.use(
    http.get(apiUrl('/v1/me'), () => HttpResponse.json({ id: 'u1', first_name: 'Г', last_name: 'Н', role: 'owner' })),
    http.get(apiUrl('/v1/family/users'), () => HttpResponse.json([makeChildUser()])),
    http.get(apiUrl('/v1/subjects'), () => HttpResponse.json(SUBJECTS)),
    http.get(apiUrl('/v1/books'), () => HttpResponse.json(books)),
    ...extra,
  );
}

function renderPage(path = '/books') {
  configureTestApi();
  const env = createTestEnv(path);
  env.store.set(sessionAtom, 'authenticated');
  render(
    <Routes>
      <Route path="/books" element={<BooksPage />} />
      <Route path="/books/:bookId" element={<BooksPage />} />
    </Routes>,
    { wrapper: env.Wrapper },
  );
}

describe('BooksPage', () => {
  it('uploads a book with the chosen metadata and closes the dialog', async () => {
    let fields: Record<string, string> = {};
    mockApi([], [
      http.post(apiUrl('/v1/books'), async ({ request }) => {
        const form = await request.formData();
        fields = Object.fromEntries([...form.entries()].filter(([, v]) => typeof v === 'string')) as Record<string, string>;
        return HttpResponse.json(makeBook(), { status: 201 });
      }),
    ]);
    renderPage();
    await userEvent.click(await screen.findByRole('button', { name: 'Загрузить задачник' }));
    const dialog = await screen.findByRole('dialog');
    await userEvent.upload(within(dialog).getByLabelText('Файл (PDF или фото)'), new File(['x'], 'b.pdf', { type: 'application/pdf' }));
    await userEvent.type(within(dialog).getByLabelText('Название'), 'Мой задачник');
    await userEvent.selectOptions(within(dialog).getByLabelText('Предмет'), 'math');
    await userEvent.selectOptions(within(dialog).getByLabelText('Класс'), 'g3');
    await userEvent.selectOptions(within(dialog).getByLabelText('Трек'), 'olympiad');
    await userEvent.click(within(dialog).getByRole('button', { name: 'Загрузить' }));
    await waitFor(() => expect(fields).toMatchObject({ title: 'Мой задачник', subject: 'math', grade: 'g3', track: 'olympiad', language: 'ru' }));
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
  });

  it('shows import progress status for a book being processed', async () => {
    mockApi([makeBook({ status: 'importing' })]);
    renderPage();
    expect(await screen.findByText('Распознаём страницы')).toBeInTheDocument();
  });

  it('shows an error state with a delete action for a failed import', async () => {
    let deleted = false;
    mockApi([makeBook({ status: 'failed' })], [
      http.get(apiUrl('/v1/books/b1'), () => HttpResponse.json(makeBook({ status: 'failed' }))),
      http.delete(apiUrl('/v1/books/b1'), () => {
        deleted = true;
        return new HttpResponse(null, { status: 204 });
      }),
    ]);
    renderPage('/books/b1');
    expect(await screen.findByText('Не удалось распознать задачник')).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Удалить задачник' }));
    await userEvent.click(within(await screen.findByRole('dialog')).getByRole('button', { name: 'Удалить задачник' }));
    await waitFor(() => expect(deleted).toBe(true));
  });

  it('offers the review of an importing book instead of the reader', async () => {
    mockApi([makeBook({ status: 'importing' })], [
      http.get(apiUrl('/v1/books/b1'), () => HttpResponse.json(makeBook({ status: 'importing' }))),
    ]);
    renderPage('/books/b1');
    expect(await screen.findByRole('link', { name: 'Проверить задания' })).toHaveAttribute('href', '/books/b1/review');
    expect(screen.queryByRole('button', { name: 'Следующая страница' })).not.toBeInTheDocument();
    expect(screen.getAllByText('нужна проверка').length).toBeGreaterThan(0);
  });

  it('lets a stuck import be deleted', async () => {
    let deleted = false;
    mockApi([makeBook({ status: 'importing' })], [
      http.get(apiUrl('/v1/books/b1'), () => HttpResponse.json(makeBook({ status: 'importing' }))),
      http.delete(apiUrl('/v1/books/b1'), () => {
        deleted = true;
        return new HttpResponse(null, { status: 204 });
      }),
    ]);
    renderPage('/books/b1');
    await userEvent.click(await screen.findByRole('button', { name: 'Удалить задачник' }));
    await userEvent.click(within(await screen.findByRole('dialog')).getByRole('button', { name: 'Удалить задачник' }));
    await waitFor(() => expect(deleted).toBe(true));
  });

  it('bulk-approves only the ticked exercises', async () => {
    let ids: unknown;
    mockApi([makeBook()], [
      http.get(apiUrl('/v1/books/b1'), () => HttpResponse.json(makeBook())),
      http.get(apiUrl('/v1/books/b1/pages/1'), () => HttpResponse.json(makeBookPage())),
      http.post(apiUrl('/v1/exercises/bulk-approve'), async ({ request }) => {
        ids = ((await request.json()) as { ids: string[] }).ids;
        return HttpResponse.json({});
      }),
    ]);
    renderPage('/books/b1');
    await userEvent.click(await screen.findByRole('checkbox', { name: 'Выбрать задачу 48' }));
    await userEvent.click(screen.getByRole('button', { name: 'Одобрить выбранные (1)' }));
    await waitFor(() => expect(ids).toEqual(['x1']));
  });

  it('rejects a candidate through the reject endpoint, not a delete', async () => {
    let ids: unknown;
    mockApi([], [
      http.get(apiUrl('/v1/exercises'), () => HttpResponse.json([makeExercise({ id: 'x9', status: 'candidate' })])),
      http.post(apiUrl('/v1/exercises/reject'), async ({ request }) => {
        ids = ((await request.json()) as { ids: string[] }).ids;
        return HttpResponse.json([]);
      }),
    ]);
    renderPage();
    await userEvent.click(await screen.findByRole('tab', { name: /База/ }));
    await userEvent.click(await screen.findByRole('button', { name: 'Отклонить' }));
    await waitFor(() => expect(ids).toEqual(['x9']));
  });

  it('lists rejected tasks with approve and delete actions', async () => {
    let approved: unknown;
    let deleted = false;
    mockApi([], [
      http.get(apiUrl('/v1/exercises'), ({ request }) =>
        HttpResponse.json(new URL(request.url).searchParams.get('status') === 'rejected' ? [makeExercise({ id: 'r1', status: 'rejected' })] : []),
      ),
      http.post(apiUrl('/v1/exercises/bulk-approve'), async ({ request }) => {
        approved = ((await request.json()) as { ids: string[] }).ids;
        return HttpResponse.json([]);
      }),
      http.delete(apiUrl('/v1/exercises/r1'), () => {
        deleted = true;
        return new HttpResponse(null, { status: 204 });
      }),
    ]);
    renderPage();
    await userEvent.click(await screen.findByRole('tab', { name: /База/ }));
    await userEvent.selectOptions(await screen.findByLabelText('Статус'), 'rejected');
    expect(screen.queryByRole('button', { name: 'Отклонить' })).not.toBeInTheDocument();
    await userEvent.click(await screen.findByRole('button', { name: 'Одобрить' }));
    await waitFor(() => expect(approved).toEqual(['r1']));
    await userEvent.click(screen.getByRole('button', { name: 'Удалить' }));
    await userEvent.click(within(await screen.findByRole('dialog')).getByRole('button', { name: 'Удалить' }));
    await waitFor(() => expect(deleted).toBe(true));
  });

  it('keeps approve disabled for a rejected task that still needs an answer', async () => {
    mockApi([], [
      http.get(apiUrl('/v1/exercises'), ({ request }) =>
        HttpResponse.json(
          new URL(request.url).searchParams.get('status') === 'rejected' ? [makeExercise({ id: 'r1', status: 'rejected', needs_answer: true })] : [],
        ),
      ),
    ]);
    renderPage();
    await userEvent.click(await screen.findByRole('tab', { name: /База/ }));
    await userEvent.selectOptions(await screen.findByLabelText('Статус'), 'rejected');
    expect(await screen.findByRole('button', { name: 'Одобрить' })).toBeDisabled();
  });

  it('keeps the page number within the book', async () => {
    mockApi([makeBook({ pages_count: 3 })], [
      http.get(apiUrl('/v1/books/b1'), () => HttpResponse.json(makeBook({ pages_count: 3 }))),
      http.get(apiUrl('/v1/books/b1/pages/:n'), ({ params }) => HttpResponse.json(makeBookPage({ page_no: Number(params.n) }))),
    ]);
    renderPage('/books/b1');
    expect(await screen.findByText('Страница 1 из 3')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Предыдущая страница' })).toBeDisabled();
    for (let i = 0; i < 5; i += 1) {
      const next = screen.getByRole('button', { name: 'Следующая страница' });
      if (!(next as HTMLButtonElement).disabled) await userEvent.click(next);
    }
    expect(await screen.findByText('Страница 3 из 3')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Следующая страница' })).toBeDisabled();
  });
});
