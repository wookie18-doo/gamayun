import { api } from '@/shared/api';
import type { Schema } from '@/shared/api';

export const weekKeys = {
  all: ['weeks'] as const,
  list: (childId: string, from?: string) => ['weeks', 'list', childId, from ?? null] as const,
  detail: (id: string) => ['weeks', 'detail', id] as const,
};

export const fetchWeeks = (childId: string, from?: string) =>
  api.request<Schema<'WeekSummaryDTO'>[]>('GET', `/v1/children/${childId}/weeks`, { query: { from } });
export const fetchWeek = (id: string) => api.request<Schema<'WeekRead'>>('GET', `/v1/weeks/${id}`);
export const postDraft = (childId: string, starts_on: string) =>
  api.request<Schema<'WeekRead'>>('POST', `/v1/children/${childId}/weeks`, { body: { starts_on } });
export const postRegenerateWeek = (id: string) => api.request<Schema<'WeekRead'>>('POST', `/v1/weeks/${id}/regenerate`);
export const postApprove = (id: string, send_at?: string | null) =>
  api.request<Schema<'WeekRead'>>('POST', `/v1/weeks/${id}/approve`, { body: send_at ? { send_at } : {} });
export const postReschedule = (id: string, send_at: string) =>
  api.request<Schema<'WeekRead'>>('POST', `/v1/weeks/${id}/reschedule`, { body: { send_at } });
export const postUnschedule = (id: string) => api.request<Schema<'WeekRead'>>('POST', `/v1/weeks/${id}/unschedule`);
export const postAssignment = (weekId: string, exercise_id: string) =>
  api.request<Schema<'AssignmentRead'>>('POST', `/v1/weeks/${weekId}/assignments`, { body: { exercise_id } });
export const postRegenerateAssignment = (id: string, body: Schema<'Wish'>) =>
  api.request<Schema<'AssignmentRead'>>('POST', `/v1/assignments/${id}/regenerate`, { body });
export const patchAssignment = (id: string, body: Schema<'AssignmentPatch'>) =>
  api.request<Schema<'AssignmentRead'>>('PATCH', `/v1/assignments/${id}`, { body });
export const removeAssignment = (id: string) => api.request<void>('DELETE', `/v1/assignments/${id}`);
