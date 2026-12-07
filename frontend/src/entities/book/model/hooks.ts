import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import type { Schema } from '@/shared/api';
import { bookKeys, fetchBook, fetchBookPage, fetchBooks, patchBook, postBookTranslation, removeBook, uploadBook } from '../api/book.api';
import type { BookFilters } from '../api/book.api';
import { booksRefetchInterval } from '../lib/polling';

export function useBooks(filters: BookFilters) {
  return useQuery({
    queryKey: bookKeys.list(filters),
    queryFn: () => fetchBooks(filters),
    refetchInterval: (query) => booksRefetchInterval(query.state.data),
  });
}

export function useBook(id: string | undefined) {
  return useQuery({ queryKey: bookKeys.detail(id ?? ''), queryFn: () => fetchBook(id ?? ''), enabled: Boolean(id) });
}

export function useBookPage(id: string | undefined, page: number) {
  return useQuery({
    queryKey: bookKeys.page(id ?? '', page),
    queryFn: () => fetchBookPage(id ?? '', page),
    enabled: Boolean(id) && page >= 1,
  });
}

function useBookMutation<V, R>(fn: (vars: V) => Promise<R>) {
  const queryClient = useQueryClient();
  return useMutation({ mutationFn: fn, onSuccess: () => queryClient.invalidateQueries({ queryKey: bookKeys.all }) });
}

export function useUploadBook() {
  return useBookMutation(uploadBook);
}

export function useUpdateBook() {
  return useBookMutation((vars: UpdateBookVars) => patchBook(vars.id, vars.body));
}

export function useDeleteBook() {
  return useBookMutation(removeBook);
}

export function useTranslateBook() {
  return useBookMutation((vars: TranslateBookVars) => postBookTranslation(vars.id, vars.language));
}

export interface UpdateBookVars {
  id: string;
  body: Schema<'BookUpdate'>;
}

export interface TranslateBookVars {
  id: string;
  language: string;
}
