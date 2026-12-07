import { api } from '@/shared/api';
import type { Schema } from '@/shared/api';

export const subjectsKey = ['subjects'] as const;

export const fetchSubjects = () => api.request<Schema<'SubjectRead'>[]>('GET', '/v1/subjects');
