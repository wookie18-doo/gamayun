import { act, renderHook, waitFor } from '@testing-library/react';
import { http, HttpResponse } from 'msw';
import { apiUrl, configureTestApi, createTestEnv, server } from '@/shared/testing';
import { weekKeys } from '../api/week.api';
import { useApproveWeek } from './hooks';

describe('week mutations', () => {
  beforeEach(() => configureTestApi());

  it('approve posts send_at and refreshes the week and its list', async () => {
    let body: unknown;
    server.use(
      http.post(apiUrl('/v1/weeks/w1/approve'), async ({ request }) => {
        body = await request.json();
        return HttpResponse.json({ id: 'w1', status: 'scheduled', assignments: [], shortfalls: [] });
      }),
    );
    const { Wrapper, queryClient } = createTestEnv();
    const spy = vi.spyOn(queryClient, 'invalidateQueries');
    const { result } = renderHook(() => useApproveWeek(), { wrapper: Wrapper });
    await act(() => result.current.mutateAsync({ id: 'w1', send_at: '2026-12-07T08:00:00Z' }));
    expect(body).toEqual({ send_at: '2026-12-07T08:00:00Z' });
    await waitFor(() => expect(spy).toHaveBeenCalledWith({ queryKey: weekKeys.all }));
  });
});
