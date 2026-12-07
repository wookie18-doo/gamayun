import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { onToast } from '@/shared/lib';
import type { ToastEvent } from '@/shared/lib';
import { sessionAtom } from '@/shared/model';
import { apiUrl, configureTestApi, createTestEnv, makeChildUser, makeFamilyUser, makeInvite, server } from '@/shared/testing';
import { FamilyPage } from '../index';

function mockApi(role: string, invites = [makeInvite()]) {
  const users = [
    makeFamilyUser({ id: 'u1', role }),
    makeFamilyUser({ id: 'u2', first_name: 'Анна', last_name: 'Новикова', role: 'parent', username: 'anna' }),
    makeChildUser('c1', 'Тимур'),
  ];
  users[1].telegram_linked = false;
  server.use(
    http.get(apiUrl('/v1/me'), () => HttpResponse.json({ id: 'u1', first_name: 'Григорий', last_name: 'Н', role, notify_submissions: true, notify_weekly: false })),
    http.get(apiUrl('/v1/family'), () => HttpResponse.json({ id: 'f1', name: 'Новиковых', timezone: 'Europe/Ljubljana' })),
    http.get(apiUrl('/v1/family/users'), () => HttpResponse.json(users)),
    http.get(apiUrl('/v1/invites'), () => HttpResponse.json(invites)),
  );
}

function renderPage() {
  configureTestApi();
  const env = createTestEnv('/family');
  env.store.set(sessionAtom, 'authenticated');
  render(<FamilyPage />, { wrapper: env.Wrapper });
}

describe('FamilyPage', () => {
  it('hides role and removal controls from a non-owner parent', async () => {
    mockApi('parent');
    renderPage();
    await screen.findByText('Анна Новикова');
    expect(screen.queryByLabelText(/Роль: /)).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /Удалить/ })).not.toBeInTheDocument();
  });

  it('toasts the server message when a role change is forbidden', async () => {
    const toasts: ToastEvent[] = [];
    const off = onToast((event) => toasts.push(event));
    mockApi('owner');
    server.use(http.patch(apiUrl('/v1/family/users/u2'), () => HttpResponse.json({ detail: 'Недостаточно прав' }, { status: 403 })));
    renderPage();
    await userEvent.selectOptions(await screen.findByLabelText('Роль: Анна Новикова'), 'child');
    await waitFor(() => expect(toasts).toEqual([{ kind: 'error', message: 'Недостаточно прав' }]));
    off();
  });

  it('shows a created invite with a formatted code, link and QR', async () => {
    mockApi('owner');
    let body: unknown;
    server.use(
      http.post(apiUrl('/v1/invites'), async ({ request }) => {
        body = await request.json();
        return HttpResponse.json({ code: 'K7PX3MQD', deep_link: 'https://t.me/gamayun_bot?start=inv_K7PX3MQD', qr_png_base64: 'AAAA' }, { status: 201 });
      }),
    );
    renderPage();
    const card = await screen.findByRole('region', { name: 'Новое приглашение' });
    await userEvent.selectOptions(await within(card).findByLabelText('Профиль ребёнка'), 'c1');
    await userEvent.click(within(card).getByRole('button', { name: 'Создать приглашение' }));
    expect(await within(card).findByText('K7PX-3MQD')).toBeInTheDocument();
    expect(within(card).getByAltText('QR-код приглашения')).toHaveAttribute('src', 'data:image/png;base64,AAAA');
    expect(within(card).getByText('https://t.me/gamayun_bot?start=inv_K7PX3MQD')).toBeInTheDocument();
    expect(body).toEqual({ role: 'child', child_user_id: 'c1' });
  });

  it('labels expired invites and offers revoke only for active ones', async () => {
    mockApi('owner', [
      makeInvite({ id: 'i1' }),
      makeInvite({ id: 'i2', expires_at: '2020-01-01T00:00:00Z' }),
    ]);
    renderPage();
    const list = await screen.findByRole('region', { name: 'Приглашения' });
    expect(await within(list).findByText('истекло')).toBeInTheDocument();
    expect(within(list).getByText('активно')).toBeInTheDocument();
    expect(within(list).getAllByRole('button', { name: 'Отозвать' })).toHaveLength(1);
  });

  it('requires names when adding a child and posts the profile', async () => {
    mockApi('owner');
    let body: unknown;
    server.use(
      http.post(apiUrl('/v1/children'), async ({ request }) => {
        body = await request.json();
        return HttpResponse.json({ id: 'c9' }, { status: 201 });
      }),
    );
    renderPage();
    await userEvent.click(await screen.findByRole('button', { name: 'Добавить ребёнка' }));
    const dialog = await screen.findByRole('dialog');
    await userEvent.click(within(dialog).getByRole('button', { name: 'Добавить ребёнка' }));
    expect(await within(dialog).findAllByText('Обязательное поле')).toHaveLength(2);
    await userEvent.type(within(dialog).getByLabelText('Имя'), 'Лев');
    await userEvent.type(within(dialog).getByLabelText('Фамилия'), 'Новиков');
    await userEvent.selectOptions(within(dialog).getByLabelText('Класс'), 'g2');
    await userEvent.click(within(dialog).getByRole('button', { name: 'Добавить ребёнка' }));
    await waitFor(() => expect(body).toEqual({ first_name: 'Лев', last_name: 'Новиков', grade: 'g2' }));
  });

  it('shows Telegram status and the child profile in the members list', async () => {
    mockApi('owner');
    renderPage();
    const members = await screen.findByRole('region', { name: 'Участники' });
    const anna = (await within(members).findByText('Анна Новикова')).closest('li') as HTMLElement;
    expect(within(anna).getByText('Telegram не привязан')).toBeInTheDocument();
    const owner = within(members).getByText('Григорий Новиков').closest('li') as HTMLElement;
    expect(within(owner).getByText('Telegram привязан')).toBeInTheDocument();
    const timur = within(members).getByText(/Тимур/).closest('li') as HTMLElement;
    expect(within(timur).getByText('2 класс · ru')).toBeInTheDocument();
  });
});
