import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { Route, Routes } from 'react-router-dom';
import { apiUrl, configureTestApi, createTestEnv, server } from '@/shared/testing';
import { LoginPage } from '../index';

function renderLogin(path: string) {
  const env = createTestEnv(path);
  render(
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route path="/plan" element={<div>plan page</div>} />
      <Route path="/week" element={<div>week page</div>} />
    </Routes>,
    { wrapper: env.Wrapper },
  );
}

describe('login', () => {
  beforeEach(() => configureTestApi(null));

  it('shows the server error detail on failure', async () => {
    server.use(http.post(apiUrl('/v1/auth/login'), () => HttpResponse.json({ detail: 'Неверные данные' }, { status: 400 })));
    renderLogin('/login');
    await userEvent.type(screen.getByLabelText('Почта'), 'a@b.co');
    await userEvent.type(screen.getByLabelText('Пароль'), 'secret123');
    await userEvent.click(screen.getByRole('button', { name: 'Войти' }));
    expect(await screen.findByText('Неверные данные')).toBeInTheDocument();
  });

  it('navigates to the next param after success', async () => {
    server.use(http.post(apiUrl('/v1/auth/login'), () => HttpResponse.json({ access_token: 'x', refresh_token: 'y' })));
    renderLogin('/login?next=%2Fplan');
    await userEvent.type(screen.getByLabelText('Почта'), 'a@b.co');
    await userEvent.type(screen.getByLabelText('Пароль'), 'secret123');
    await userEvent.click(screen.getByRole('button', { name: 'Войти' }));
    expect(await screen.findByText('plan page')).toBeInTheDocument();
  });

  it('rejects an invalid email without calling the server', async () => {
    renderLogin('/login');
    await userEvent.type(screen.getByLabelText('Почта'), 'nope');
    await userEvent.type(screen.getByLabelText('Пароль'), 'secret123');
    await userEvent.click(screen.getByRole('button', { name: 'Войти' }));
    expect(await screen.findByText('Введите корректную почту')).toBeInTheDocument();
  });
});
