import { ApiError } from './errors';
import type { TokenPair, TokenStorage } from './token-storage';

export type HttpMethod = 'GET' | 'POST' | 'PUT' | 'PATCH' | 'DELETE';
export type QueryValue = string | number | boolean | null | undefined | string[];

export interface RequestOptions {
  query?: Record<string, QueryValue>;
  body?: unknown;
  form?: FormData;
  signal?: AbortSignal;
  anonymous?: boolean;
}

export interface HttpClientConfig {
  baseUrl: string;
  storage: TokenStorage;
  onSessionExpired?: () => void;
}

export class HttpClient {
  private readonly config: HttpClientConfig;
  private refreshing: Promise<boolean> | null = null;

  constructor(config: HttpClientConfig) {
    this.config = config;
  }

  get tokens(): TokenStorage {
    return this.config.storage;
  }

  async request<T = unknown>(method: HttpMethod, path: string, opts: RequestOptions = {}): Promise<T> {
    const first = await this.send(method, path, opts);
    if (first.status !== 401 || opts.anonymous) {
      return this.parse<T>(first);
    }
    if (!(await this.refreshOnce())) {
      throw await this.toError(first);
    }
    return this.parse<T>(await this.send(method, path, opts));
  }

  private url(path: string, query?: Record<string, QueryValue>): string {
    const url = new URL(`${this.config.baseUrl}${path}`, window.location.origin);
    Object.entries(query ?? {}).forEach(([key, value]) => {
      const items = Array.isArray(value) ? value : [value];
      items.forEach((item) => {
        if (item !== undefined && item !== null && item !== '') {
          url.searchParams.append(key, String(item));
        }
      });
    });
    return url.href;
  }

  private async send(method: HttpMethod, path: string, opts: RequestOptions): Promise<Response> {
    const headers = new Headers();
    const tokens = this.config.storage.get();
    if (tokens && !opts.anonymous) {
      headers.set('Authorization', `Bearer ${tokens.access}`);
    }
    let body: BodyInit | undefined;
    if (opts.form) {
      body = opts.form;
    } else if (opts.body !== undefined) {
      headers.set('Content-Type', 'application/json');
      body = JSON.stringify(opts.body);
    }
    try {
      return await fetch(this.url(path, opts.query), { method, headers, body, signal: opts.signal });
    } catch (cause) {
      if (cause instanceof DOMException && cause.name === 'AbortError') {
        throw cause;
      }
      throw new ApiError(0, 'Network error');
    }
  }

  // Parallel 401s must share one refresh or the rotated token is rejected
  private refreshOnce(): Promise<boolean> {
    if (!this.refreshing) {
      this.refreshing = this.refresh().finally(() => {
        this.refreshing = null;
      });
    }
    return this.refreshing;
  }

  private async refresh(): Promise<boolean> {
    const refreshToken = this.config.storage.get()?.refresh;
    if (refreshToken) {
      try {
        const response = await fetch(this.url('/v1/auth/refresh'), {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ refresh_token: refreshToken }),
        });
        if (response.ok) {
          const data = (await response.json()) as RefreshResponse;
          const pair: TokenPair = { access: data.access_token, refresh: data.refresh_token ?? refreshToken };
          this.config.storage.set(pair);
          return true;
        }
      } catch {
        // fall through to session expiry
      }
    }
    this.config.storage.clear();
    this.config.onSessionExpired?.();
    return false;
  }

  private async toError(response: Response): Promise<ApiError> {
    let detail: unknown;
    try {
      detail = ((await response.json()) as ErrorBody).detail;
    } catch {
      detail = undefined;
    }
    return new ApiError(response.status, `HTTP ${response.status}`, detail);
  }

  private async parse<T>(response: Response): Promise<T> {
    if (!response.ok) {
      throw await this.toError(response);
    }
    if (response.status === 204) {
      return undefined as T;
    }
    const text = await response.text();
    return (text ? JSON.parse(text) : undefined) as T;
  }
}

interface RefreshResponse {
  access_token: string;
  refresh_token?: string | null;
}

interface ErrorBody {
  detail?: unknown;
}

export function createHttpClient(config: HttpClientConfig): HttpClient {
  return new HttpClient(config);
}
