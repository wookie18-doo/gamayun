import { act, renderHook, waitFor } from '@testing-library/react';
import { http, HttpResponse } from 'msw';
import { sessionAtom } from '@/shared/model';
import { apiUrl, configureTestApi, createTestEnv, server } from '@/shared/testing';
import { can } from './permissions';
import { useAuth } from './use-auth';

describe('permissions', () => {
  it('owner can manage the family, parent cannot', () => {
    expect(can('owner', 'family:manage')).toBe(true);
    expect(can('parent', 'family:manage')).toBe(false);
  });

  it('parent can edit weeks and invite children but not parents', () => {
    expect(can('parent', 'week:edit')).toBe(true);
    expect(can('parent', 'invite:child')).toBe(true);
    expect(can('parent', 'invite:parent')).toBe(false);
  });

  it('child has no parent panel rights', () => {
    expect(can('child', 'week:edit')).toBe(false);
    expect(can('child', 'content:manage')).toBe(false);
  });
});

describe('useAuth', () => {
  it('login stores tokens and marks the session authenticated', async () => {
    const storage = configureTestApi(null);
    server.use(
      http.post(apiUrl('/v1/auth/login'), () => HttpResponse.json({ access_token: 'x', refresh_token: 'y' })),
    );
    const { Wrapper, store } = createTestEnv();
    const { result } = renderHook(() => useAuth(), { wrapper: Wrapper });
    await act(() => result.current.login({ email: 'a@b.c', password: 'secret123' }));
    expect(storage.get()).toEqual({ access: 'x', refresh: 'y' });
    expect(store.get(sessionAtom)).toBe('authenticated');
  });

  it('register posts invite_code only when given, then logs in', async () => {
    configureTestApi(null);
    let body: Record<string, unknown> = {};
    server.use(
      http.post(apiUrl('/v1/users/register'), async ({ request }) => {
        body = (await request.json()) as Record<string, unknown>;
        return HttpResponse.json({ id: '1' }, { status: 201 });
      }),
      http.post(apiUrl('/v1/auth/login'), () => HttpResponse.json({ access_token: 'x', refresh_token: 'y' })),
    );
    const { Wrapper, store } = createTestEnv();
    const { result } = renderHook(() => useAuth(), { wrapper: Wrapper });
    await act(() =>
      result.current.register({ email: 'a@b.c', password: 'secret123', first_name: 'А', last_name: 'Б', invite_code: '' }),
    );
    expect(body).not.toHaveProperty('invite_code');
    await waitFor(() => expect(store.get(sessionAtom)).toBe('authenticated'));
  });

  it('logout clears tokens and marks the session anonymous', async () => {
    const storage = configureTestApi();
    const { Wrapper, store } = createTestEnv();
    store.set(sessionAtom, 'authenticated');
    const { result } = renderHook(() => useAuth(), { wrapper: Wrapper });
    act(() => result.current.logout());
    expect(storage.get()).toBeNull();
    expect(store.get(sessionAtom)).toBe('anonymous');
  });
});
