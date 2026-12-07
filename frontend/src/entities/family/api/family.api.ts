import { api, queryKeys } from '@/shared/api';
import type { Schema } from '@/shared/api';

export const familyKey = ['family'] as const;
export const invitesKey = ['invites'] as const;
export const familyUsersKey = queryKeys.familyUsers;

export const fetchFamily = () => api.request<Schema<'FamilyRead'>>('GET', '/v1/family');
export const patchFamily = (body: Schema<'FamilyUpdate'>) => api.request<Schema<'FamilyRead'>>('PATCH', '/v1/family', { body });
export const fetchFamilyUsers = () => api.request<Schema<'FamilyUserRead'>[]>('GET', '/v1/family/users');
export const patchFamilyUser = (id: string, body: Schema<'FamilyUserUpdate'>) =>
  api.request<Schema<'FamilyUserRead'>>('PATCH', `/v1/family/users/${id}`, { body });
export const deleteFamilyUser = (id: string) => api.request<void>('DELETE', `/v1/family/users/${id}`);
export const fetchInvites = () => api.request<Schema<'InviteRead'>[]>('GET', '/v1/invites');
export const postInvite = (body: Schema<'InviteCreate'>) => api.request<Schema<'InviteCreatedRead'>>('POST', '/v1/invites', { body });
export const deleteInvite = (id: string) => api.request<void>('DELETE', `/v1/invites/${id}`);
