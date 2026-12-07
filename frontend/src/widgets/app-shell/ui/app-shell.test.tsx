import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { Route, Routes } from 'react-router-dom';
import { sessionAtom } from '@/shared/model';
import { apiUrl, configureTestApi, createTestEnv, makeChildUser, server } from '@/shared/testing';
import { AppShell } from './app-shell';

const me = { id: 'u1', first_name: 'Григорий', last_name: 'Н', role: 'owner', email: 'g@x.y' };

function mockShell(queueSize: number) {
  server.use(
    http.get(apiUrl('/v1/me'), () => HttpResponse.json(me)),
    http.get(apiUrl('/v1/family/users'), () =>
      HttpResponse.json([makeChildUser()]),
    ),
    http.get(apiUrl('/v1/review-queue'), () => HttpResponse.json(Array.from({ length: queueSize }, (_, i) => ({ assignment_id: String(i) })))),
  );
}

function renderShell(path = '/plan') {
  configureTestApi();
  const env = createTestEnv(path);
  env.store.set(sessionAtom, 'authenticated');
  render(
    <Routes>
      <Route element={<AppShell />}>
        <Route path="/plan" element={<div>plan content</div>} />
        <Route path="/week" element={<div>week content</div>} />
      </Route>
    </Routes>,
    { wrapper: env.Wrapper },
  );
}

describe('AppShell', () => {
  it('marks the active section and renders the outlet', async () => {
    mockShell(0);
    renderShell('/plan');
    expect(await screen.findByText('plan content')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: /План/ })).toHaveAttribute('aria-current', 'page');
    expect(screen.getByRole('link', { name: /Неделя/ })).not.toHaveAttribute('aria-current');
  });

  it('shows the review queue size as a badge', async () => {
    mockShell(6);
    renderShell();
    expect(await screen.findByLabelText('В очереди: 6')).toHaveTextContent('6');
  });

  it('hides the badge when the queue is empty', async () => {
    mockShell(0);
    renderShell();
    await screen.findByText('plan content');
    expect(screen.queryByLabelText(/В очереди/)).not.toBeInTheDocument();
  });

  it('toggles the dark theme', async () => {
    mockShell(0);
    renderShell();
    await userEvent.click(await screen.findByRole('button', { name: 'Переключить тему' }));
    expect(document.documentElement.classList.contains('dark')).toBe(true);
    document.documentElement.classList.remove('dark');
  });

  it('shows the selected child grade and language under the name', async () => {
    mockShell(0);
    renderShell();
    expect(await screen.findByText('2 класс · ru')).toBeInTheDocument();
  });
});
