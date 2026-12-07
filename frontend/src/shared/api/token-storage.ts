export interface TokenPair {
  access: string;
  refresh: string | null;
}

export interface TokenStorage {
  get(): TokenPair | null;
  set(pair: TokenPair): void;
  clear(): void;
}
