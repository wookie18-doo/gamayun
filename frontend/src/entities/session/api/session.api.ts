import { api } from '@/shared/api';
import type { Schema } from '@/shared/api';

export const meKey = ['me'] as const;

export function fetchMe(): Promise<Schema<'MeRead'>> {
  return api.request('GET', '/v1/me');
}

export function patchMe(body: Schema<'MeUpdate'>): Promise<Schema<'MeRead'>> {
  return api.request('PATCH', '/v1/me', { body });
}

export function postTelegramLink(): Promise<Schema<'TelegramLinkRead'>> {
  return api.request('POST', '/v1/me/telegram-link');
}

export function postLogin(body: Schema<'LoginRequest'>): Promise<Schema<'TokenResponse'>> {
  return api.request('POST', '/v1/auth/login', { body, anonymous: true });
}

export function postRegister(body: Schema<'UserCreate'>): Promise<Schema<'UserRead'>> {
  return api.request('POST', '/v1/users/register', { body, anonymous: true });
}
