import { api, queryKeys } from '@/shared/api';
import type { Schema } from '@/shared/api';

export const childUsersKey = queryKeys.familyUsers;
export const childProfileKey = (id: string) => ['child-profile', id] as const;

export const fetchChildUsers = () => api.request<Schema<'FamilyUserRead'>[]>('GET', '/v1/family/users');
export const postChild = (body: Schema<'ChildCreate'>) => api.request<Schema<'ChildRead'>>('POST', '/v1/children', { body });
export const fetchChildProfile = (id: string) => api.request<Schema<'ChildProfileRead'>>('GET', `/v1/children/${id}`);
export const patchChild = (id: string, body: Schema<'ChildProfileUpdate'>) =>
  api.request<Schema<'ChildProfileRead'>>('PATCH', `/v1/children/${id}`, { body });
