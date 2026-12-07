import { configureApi, createHttpClient } from '@/shared/api';
import type { TokenPair, TokenStorage } from '@/shared/api';

export const TEST_BASE = 'http://api.test/api';

export function configureTestApi(initial: TokenPair | null = { access: 'a1', refresh: 'r1' }): TokenStorage {
  let value = initial;
  const storage: TokenStorage = {
    get: () => value,
    set: (pair) => {
      value = pair;
    },
    clear: () => {
      value = null;
    },
  };
  configureApi(createHttpClient({ baseUrl: TEST_BASE, storage }));
  return storage;
}

export function apiUrl(path: string): string {
  return `${TEST_BASE}${path}`;
}
