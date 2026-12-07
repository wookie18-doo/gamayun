import { HttpClient } from './http-client';
import type { TokenStorage } from './token-storage';

export { ApiError, errorMessage, isNoPlanError, localizeApiError } from './errors';
export { createHttpClient, HttpClient } from './http-client';
export type { HttpMethod, QueryValue, RequestOptions } from './http-client';
export type { TokenPair, TokenStorage } from './token-storage';
export type { components, paths } from './generated/schema';
export type { Schema } from './types';

let current: HttpClient | null = null;

export function configureApi(client: HttpClient): void {
  current = client;
}

export const api = {
  get tokens(): TokenStorage {
    if (!current) {
      throw new Error('API client is not configured');
    }
    return current.tokens;
  },
  request<T = unknown>(...args: Parameters<HttpClient['request']>): Promise<T> {
    if (!current) {
      throw new Error('API client is not configured');
    }
    return current.request<T>(...args);
  },
};
export { queryKeys } from './query-keys';
