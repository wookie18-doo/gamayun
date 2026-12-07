import { act, renderHook } from '@testing-library/react';
import { http, HttpResponse } from 'msw';
import { apiUrl, configureTestApi, createTestEnv, server } from '@/shared/testing';
import { booksRefetchInterval } from '../lib/polling';
import { useUploadBook } from './hooks';

const book = (status: string, pages_count = 0) => ({ id: status, status, pages_count });

describe('book polling', () => {
  it('polls while a book has no recognized pages yet', () => {
    expect(booksRefetchInterval([book('ready'), book('importing')] as never)).toBe(5000);
    expect(booksRefetchInterval([book('uploaded')] as never)).toBe(5000);
    expect(booksRefetchInterval([book('importing', 12)] as never)).toBe(false);
  });

  it('stops once every book is ready or failed', () => {
    expect(booksRefetchInterval([book('ready'), book('failed')] as never)).toBe(false);
    expect(booksRefetchInterval(undefined)).toBe(false);
  });
});

describe('book upload', () => {
  it('sends multipart without a JSON content type', async () => {
    configureTestApi();
    let contentType: string | null = null;
    let fields: string[] = [];
    server.use(
      http.post(apiUrl('/v1/books'), async ({ request }) => {
        contentType = request.headers.get('Content-Type');
        fields = [...(await request.formData()).keys()].sort();
        return HttpResponse.json({ id: 'b1' }, { status: 201 });
      }),
    );
    const { Wrapper } = createTestEnv();
    const { result } = renderHook(() => useUploadBook(), { wrapper: Wrapper });
    await act(() =>
      result.current.mutateAsync({
        file: new File(['x'], 'b.pdf', { type: 'application/pdf' }),
        title: 'T', subject: 'math', grade: 'g2', track: 'regular', language: 'ru',
      }),
    );
    expect(contentType).toMatch(/^multipart\/form-data/);
    expect(fields).toEqual(['file', 'grade', 'language', 'subject', 'title', 'track']);
  });
});
