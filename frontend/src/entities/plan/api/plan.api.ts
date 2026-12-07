import { api } from '@/shared/api';
import type { Schema } from '@/shared/api';

export const planKey = (childId: string) => ['plan', childId] as const;

export const fetchPlan = (childId: string) => api.request<Schema<'PlanDTO'>>('GET', `/v1/children/${childId}/plan`);
export const putPlan = (childId: string, body: Schema<'PlanUpdate'>) =>
  api.request<Schema<'PlanDTO'>>('PUT', `/v1/children/${childId}/plan`, { body });
