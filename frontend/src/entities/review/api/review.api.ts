import { api } from '@/shared/api';
import type { Schema } from '@/shared/api';

export const reviewKeys = {
  queue: (childId?: string) => ['review', 'queue', childId ?? null] as const,
  all: ['review'] as const,
  submission: (id: string) => ['review', 'submission', id] as const,
};

export const fetchQueue = (child?: string) => api.request<Schema<'ReviewItemRead'>[]>('GET', '/v1/review-queue', { query: { child } });
export const postConfirmAi = (ids: string[]) => api.request<unknown>('POST', '/v1/review/confirm-ai', { body: { ids } });
export const postResult = (assignmentId: string, body: Schema<'ResultInput'>) =>
  api.request<Schema<'AssignmentResultDTO'>>('POST', `/v1/assignments/${assignmentId}/result`, { body });
export const fetchSubmission = (id: string) => api.request<Schema<'SubmissionRead'>>('GET', `/v1/submissions/${id}`);
