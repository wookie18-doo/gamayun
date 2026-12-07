import type { TokenPair, TokenStorage } from '@/shared/api/token-storage';

const KEY = 'gamayun.tokens';

export const localTokenStorage: TokenStorage = {
  get(): TokenPair | null {
    const raw = localStorage.getItem(KEY);
    if (!raw) {
      return null;
    }
    try {
      return JSON.parse(raw) as TokenPair;
    } catch {
      return null;
    }
  },
  set(pair: TokenPair): void {
    localStorage.setItem(KEY, JSON.stringify(pair));
  },
  clear(): void {
    localStorage.removeItem(KEY);
  },
};
