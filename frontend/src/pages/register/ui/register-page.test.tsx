import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { Route, Routes } from 'react-router-dom';
import { apiUrl, configureTestApi, createTestEnv, server } from '@/shared/testing';
import { RegisterPage } from '../index';

describe('register', () => {
  beforeEach(() => configureTestApi(null));

  function renderRegister(path = '/register') {
    const env = createTestEnv(path);
    render(
      <Routes>
        <Route path="/register" element={<RegisterPage />} />
        <Route path="/week" element={<div>week page</div>} />
      </Routes>,
      { wrapper: env.Wrapper },
    );
  }

  async function fill(code?: string) {
    await userEvent.type(screen.getByLabelText('Имя'), 'Анна');
    await userEvent.type(screen.getByLabelText('Фамилия'), 'Иванова');
    await userEvent.type(screen.getByLabelText('Почта'), 'a@b.co');
    await userEvent.type(screen.getByLabelText('Пароль'), 'secret123');
    if (code) {
      await userEvent.type(screen.getByLabelText('Код приглашения (необязательно)'), code);
    }
    await userEvent.click(screen.getByRole('button', { name: 'Создать аккаунт' }));
  }

  it('requires a password of at least 8 characters', async () => {
    renderRegister();
    await userEvent.type(screen.getByLabelText('Пароль'), 'short');
    await userEvent.click(screen.getByRole('button', { name: 'Создать аккаунт' }));
    expect(await screen.findByText('Пароль не короче 8 символов')).toBeInTheDocument();
  });

  it('omits invite_code when the field is empty', async () => {
    let body: Record<string, unknown> = {};
    server.use(
      http.post(apiUrl('/v1/users/register'), async ({ request }) => {
        body = (await request.json()) as Record<string, unknown>;
        return HttpResponse.json({ id: '1' }, { status: 201 });
      }),
      http.post(apiUrl('/v1/auth/login'), () => HttpResponse.json({ access_token: 'x', refresh_token: 'y' })),
    );
    renderRegister();
    await fill();
    await waitFor(() => expect(screen.getByText('week page')).toBeInTheDocument());
    expect(body).not.toHaveProperty('invite_code');
  });

  it('sends the code from the ?code= param', async () => {
    let body: Record<string, unknown> = {};
    server.use(
      http.post(apiUrl('/v1/users/register'), async ({ request }) => {
        body = (await request.json()) as Record<string, unknown>;
        return HttpResponse.json({ id: '1' }, { status: 201 });
      }),
      http.post(apiUrl('/v1/auth/login'), () => HttpResponse.json({ access_token: 'x', refresh_token: 'y' })),
    );
    renderRegister('/register?code=K7PX3MQD');
    await fill();
    await waitFor(() => expect(body.invite_code).toBe('K7PX3MQD'));
  });
});
