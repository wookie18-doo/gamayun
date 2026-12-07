import { api } from '@/shared/api';
import type { Schema } from '@/shared/api';

export const exerciseKeys = {
  all: ['exercises'] as const,
  list: (filters: ExerciseFilters) => ['exercises', 'list', filters] as const,
  translations: (id: string) => ['exercises', 'translations', id] as const,
};

export interface ExerciseFilters {
  book?: string;
  status?: Schema<'ExerciseStatus'>;
  subject?: string;
  task_type?: string;
  grade?: Schema<'Grade'>;
  track?: Schema<'Track'>;
  language?: Schema<'Language'>;
  q?: string;
  limit?: number;
  offset?: number;
}

export const fetchExercises = (filters: ExerciseFilters) =>
  api.request<Schema<'ExerciseRead'>[]>('GET', '/v1/exercises', { query: { ...filters } });
export const patchExercise = (id: string, body: Schema<'app__api__v1__exercises__schema__ExerciseUpdate'>) =>
  api.request<Schema<'ExerciseRead'>>('PATCH', `/v1/exercises/${id}`, { body });
export const removeExercise = (id: string) => api.request<void>('DELETE', `/v1/exercises/${id}`);
export const rejectExercises = (ids: string[]) =>
  api.request<Schema<'ExerciseRead'>[]>('POST', '/v1/exercises/reject', { body: { ids } });
export const bulkApprove = (ids: string[]) => api.request<unknown>('POST', '/v1/exercises/bulk-approve', { body: { ids } });
export const putExerciseMedia = (id: string, files: File[]) => {
  const form = new FormData();
  files.forEach((file) => form.append('files', file, file.name));
  return api.request<Schema<'ExerciseRead'>>('PUT', `/v1/exercises/${id}/media`, { form });
};
export const removeExerciseMedia = (id: string) => api.request<Schema<'ExerciseRead'>>('DELETE', `/v1/exercises/${id}/media`);
export const postGenerate = (body: Schema<'PromptGenerateRequest'>) =>
  api.request<Schema<'ExerciseRead'>[]>('POST', '/v1/exercises/generate', { body });
export const postVariant = (id: string, body: Schema<'VariantRequest'>) =>
  api.request<Schema<'ExerciseRead'>>('POST', `/v1/exercises/${id}/variants`, { body });
export const fetchTranslations = (id: string) => api.request<Schema<'ExerciseRead'>[]>('GET', `/v1/exercises/${id}/translations`);
export const postTranslation = (id: string, language: string) =>
  api.request<unknown>('POST', `/v1/exercises/${id}/translations`, { body: { language } });
