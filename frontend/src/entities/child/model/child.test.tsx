import { act, renderHook, waitFor } from '@testing-library/react';
import { http, HttpResponse } from 'msw';
import { apiUrl, configureTestApi, createTestEnv, server } from '@/shared/testing';
import { useChildren } from './use-children';
import { useSelectedChild } from './use-selected-child';

const user = (id: string, role: string) => ({
  id, email: `${id}@x.y`, username: id, first_name: id, last_name: 'L', role, is_active: true,
});

function mockUsers(list: ReturnType<typeof user>[]) {
  server.use(http.get(apiUrl('/v1/family/users'), () => HttpResponse.json(list)));
}

describe('children', () => {
  beforeEach(() => configureTestApi());

  it('useChildren returns only users with the child role', async () => {
    mockUsers([user('p1', 'owner'), user('c1', 'child'), user('c2', 'child')]);
    const { Wrapper } = createTestEnv();
    const { result } = renderHook(() => useChildren(), { wrapper: Wrapper });
    await waitFor(() => expect(result.current.isSuccess).toBe(true));
    expect(result.current.data?.map((c) => c.id)).toEqual(['c1', 'c2']);
  });

  it('useSelectedChild is null when the family has no children', async () => {
    mockUsers([user('p1', 'owner')]);
    const { Wrapper } = createTestEnv();
    const { result } = renderHook(() => useSelectedChild(), { wrapper: Wrapper });
    await waitFor(() => expect(result.current.isLoading).toBe(false));
    expect(result.current.child).toBeNull();
  });

  it('useSelectedChild falls back to the first child and follows setChildId', async () => {
    mockUsers([user('c1', 'child'), user('c2', 'child')]);
    const { Wrapper } = createTestEnv();
    const { result } = renderHook(() => useSelectedChild(), { wrapper: Wrapper });
    await waitFor(() => expect(result.current.child?.id).toBe('c1'));
    act(() => result.current.setChildId('c2'));
    await waitFor(() => expect(result.current.child?.id).toBe('c2'));
  });
});
