import { api } from '@/shared/api';
import type { Schema } from '@/shared/api';

export const bookKeys = {
  all: ['books'] as const,
  list: (filters: BookFilters) => ['books', 'list', filters] as const,
  detail: (id: string) => ['books', 'detail', id] as const,
  page: (id: string, page: number) => ['books', 'page', id, page] as const,
};

export interface BookFilters {
  scope?: Schema<'BookScope'>;
  grade?: Schema<'Grade'>;
  track?: Schema<'Track'>;
  language?: Schema<'Language'>;
}

export interface UploadBookInput {
  file: File;
  title: string;
  subject: string;
  grade: Schema<'Grade'>;
  track: Schema<'Track'>;
  language: Schema<'Language'>;
  author?: string;
}

export const fetchBooks = (filters: BookFilters) => api.request<Schema<'BookRead'>[]>('GET', '/v1/books', { query: { ...filters } });
export const fetchBook = (id: string) => api.request<Schema<'BookRead'>>('GET', `/v1/books/${id}`);
export const fetchBookPage = (id: string, page: number) =>
  api.request<Schema<'BookPageRead'>>('GET', `/v1/books/${id}/pages/${page}`);
export const patchBook = (id: string, body: Schema<'BookUpdate'>) =>
  api.request<Schema<'BookRead'>>('PATCH', `/v1/books/${id}`, { body });
export const removeBook = (id: string) => api.request<void>('DELETE', `/v1/books/${id}`);
export const postBookTranslation = (id: string, language: string) =>
  api.request<unknown>('POST', `/v1/books/${id}/translations`, { body: { language } });

export function uploadBook(input: UploadBookInput): Promise<Schema<'BookRead'>> {
  const form = new FormData();
  Object.entries(input).forEach(([key, value]) => {
    if (value !== undefined && value !== '') {
      form.append(key, value as string | Blob);
    }
  });
  return api.request('POST', '/v1/books', { form });
}
