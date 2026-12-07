import { useQueries, useQuery, useQueryClient } from '@tanstack/react-query';
import type { Query } from '@tanstack/react-query';
import type { Schema } from '@/shared/api';
import { bookKeys, fetchBook, fetchBookPage } from '../api/book.api';

const POLL_MS = 5000;

// BookRead has no counters, so the review state comes from the page endpoint
export function useBookReview(bookId: string | undefined) {
  const queryClient = useQueryClient();
  const id = bookId ?? '';
  const anyUnrecognized = (count: number | undefined) =>
    Array.from({ length: count ?? 0 }, (_, index) => queryClient.getQueryData<Schema<'BookPageRead'>>(bookKeys.page(id, index + 1))).some(
      (page) => page?.kind === null,
    );
  const book = useQuery({
    queryKey: bookKeys.detail(id),
    queryFn: () => fetchBook(id),
    enabled: Boolean(bookId),
    refetchInterval: (query) => (anyUnrecognized(query.state.data?.pages_count) ? POLL_MS : false),
  });
  const pageCount = book.data?.pages_count ?? 0;
  const results = useQueries({
    queries: Array.from({ length: pageCount }, (_, index) => ({
      queryKey: bookKeys.page(id, index + 1),
      queryFn: () => fetchBookPage(id, index + 1),
      refetchInterval: (query: Query<Schema<'BookPageRead'>>) => (query.state.data?.kind === null ? POLL_MS : false),
    })),
  });
  const pages = results.map((result) => result.data);
  const candidates = pages.flatMap((page) => page?.exercises ?? []).filter((item) => item.status === 'candidate');
  return {
    book,
    pages,
    candidates,
    pending: candidates.length,
    recognizing: pages.some((page) => page?.kind === null),
    loading: book.isLoading || results.some((result) => result.isLoading),
  };
}

export function useInvalidateBooks() {
  const queryClient = useQueryClient();
  return () => queryClient.invalidateQueries({ queryKey: bookKeys.all });
}
