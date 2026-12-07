import { api } from '@/shared/api';
import type { Schema } from '@/shared/api';

export const progressKey = (childId: string) => ['progress', childId] as const;

export const fetchProgress = (childId: string) => api.request<Schema<'ProgressDTO'>>('GET', `/v1/children/${childId}/progress`);
