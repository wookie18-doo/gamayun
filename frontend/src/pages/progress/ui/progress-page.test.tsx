import { render, screen, within } from '@testing-library/react';
import { http, HttpResponse } from 'msw';
import { sessionAtom } from '@/shared/model';
import { apiUrl, configureTestApi, createTestEnv, makeChildUser, server } from '@/shared/testing';
import { ProgressPage } from '../index';

const level = (over: Record<string, unknown>) => ({
  subject_code: 'math', topic_code: 't', topic_name: 'Логика', level: 7, attempts: 10, correct: 8, ...over,
});

function mockApi(progress: Record<string, unknown>, weeks: unknown[] = []) {
  server.use(
    http.get(apiUrl('/v1/me'), () => HttpResponse.json({ id: 'u1', first_name: 'Г', last_name: 'Н', role: 'owner' })),
    http.get(apiUrl('/v1/family/users'), () => HttpResponse.json([makeChildUser()])),
    http.get(apiUrl('/v1/review-queue'), () => HttpResponse.json([])),
    http.get(apiUrl('/v1/children/c1/progress'), () => HttpResponse.json({ child_id: 'c1', levels: [], error_topics: [], week: null, ...progress })),
    http.get(apiUrl('/v1/children/c1/weeks'), () => HttpResponse.json(weeks)),
  );
}

function renderPage() {
  configureTestApi();
  const env = createTestEnv('/progress');
  env.store.set(sessionAtom, 'authenticated');
  render(<ProgressPage />, { wrapper: env.Wrapper });
}

describe('ProgressPage', () => {
  it('shows accuracy as correct over attempts and a dash without attempts', async () => {
    mockApi({
      levels: [level({ topic_name: 'Логика' }), level({ topic_code: 'u', topic_name: 'Геометрия', attempts: 0, correct: 0, level: 1 })],
    });
    renderPage();
    const logic = (await screen.findByText('Логика')).closest('li') as HTMLElement;
    expect(within(logic).getByText('80% верно')).toBeInTheDocument();
    const geometry = screen.getByText('Геометрия').closest('li') as HTMLElement;
    expect(within(geometry).getByText('—')).toBeInTheDocument();
  });

  it('says there is no week data when week is null', async () => {
    mockApi({ week: null });
    renderPage();
    expect(await screen.findByText('Нет данных за неделю')).toBeInTheDocument();
  });

  it('shows week totals', async () => {
    mockApi({ week: { week_id: 'w1', starts_on: '2026-12-07', total: 20, done: 14, not_done: 3, checking: 1, to_do: 2, carried: 3 } });
    renderPage();
    const totals = await screen.findByRole('region', { name: 'Итоги' });
    expect(within(totals).getByText('14')).toBeInTheDocument();
    expect(within(totals).getByText('из 20')).toBeInTheDocument();
  });

  it('lists error topics by frequency, most frequent first', async () => {
    mockApi({
      error_topics: [
        { subject_code: 'spelling', topic_code: 'a', topic_name: 'Безударные', errors: 3 },
        { subject_code: 'math', topic_code: 'b', topic_name: 'Комбинаторика', errors: 4 },
      ],
    });
    renderPage();
    const section = await screen.findByRole('region', { name: 'Типичные ошибки' });
    const rows = within(section).getAllByRole('listitem').map((row) => row.textContent ?? '');
    expect(rows[0]).toContain('Комбинаторика');
    expect(rows[1]).toContain('Безударные');
  });

  it('draws one bar per week split into done, carried and not done', async () => {
    mockApi({}, [
      { id: 'w1', child_id: 'c1', starts_on: '2026-11-30', status: 'closed', send_at: null, total: 20, done: 14, carried: 3, not_done: 3 },
      { id: 'w2', child_id: 'c1', starts_on: '2026-12-07', status: 'sent', send_at: null, total: 20, done: 5, carried: 0, not_done: 0 },
    ]);
    renderPage();
    const chart = await screen.findByRole('img', { name: 'Сделано, перенесено и не сделано по неделям' });
    const bars = chart.querySelectorAll('[data-week]');
    expect(bars).toHaveLength(2);
    const counts = (bar: Element) =>
      Object.fromEntries([...bar.querySelectorAll('[data-segment]')].map((el) => [el.getAttribute('data-segment'), el.getAttribute('data-count')]));
    expect(counts(bars[0])).toEqual({ done: '14', carried: '3', not_done: '3' });
    expect(counts(bars[1])).toEqual({ done: '5', carried: '0', not_done: '0' });
    expect(screen.getByText('перенесено')).toBeInTheDocument();
    expect(screen.getByText('не сделано')).toBeInTheDocument();
  });
});
