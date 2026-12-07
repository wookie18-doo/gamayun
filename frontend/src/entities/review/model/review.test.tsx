import { renderHook, waitFor } from '@testing-library/react';
import { http, HttpResponse } from 'msw';
import { apiUrl, configureTestApi, createTestEnv, server } from '@/shared/testing';
import { sortReviewItems } from '../lib/sort';
import { useReviewQueue } from './hooks';

describe('review queue', () => {
  it('returns an empty list when nothing waits', async () => {
    configureTestApi();
    server.use(http.get(apiUrl('/v1/review-queue'), () => HttpResponse.json([])));
    const { Wrapper } = createTestEnv();
    const { result } = renderHook(() => useReviewQueue(), { wrapper: Wrapper });
    await waitFor(() => expect(result.current.isSuccess).toBe(true));
    expect(result.current.data).toEqual([]);
  });

  it('sorts items needing attention first, keeping order otherwise', () => {
    const items = [
      { assignment_id: 'a', needs_attention: false },
      { assignment_id: 'b', needs_attention: true },
      { assignment_id: 'c', needs_attention: false },
    ];
    expect(sortReviewItems(items as never).map((i) => i.assignment_id)).toEqual(['b', 'a', 'c']);
  });
});
