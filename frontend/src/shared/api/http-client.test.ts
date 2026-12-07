import { http, HttpResponse } from 'msw';
import { server } from '@/shared/testing/server';
import { ApiError } from './errors';
import { createHttpClient } from './http-client';
import type { TokenPair } from './token-storage';

const BASE = 'http://api.test/api';

function memoryStorage(initial: TokenPair | null) {
  let value = initial;
  return {
    get: () => value,
    set: (pair: TokenPair) => {
      value = pair;
    },
    clear: () => {
      value = null;
    },
  };
}

function setup(initial: TokenPair | null = { access: 'a1', refresh: 'r1' }) {
  const storage = memoryStorage(initial);
  const onSessionExpired = vi.fn();
  const client = createHttpClient({ baseUrl: BASE, storage, onSessionExpired });
  return { storage, onSessionExpired, client };
}

describe('http client', () => {
  it('attaches the bearer token', async () => {
    let header: string | null = null;
    server.use(
      http.get(`${BASE}/v1/me`, ({ request }) => {
        header = request.headers.get('Authorization');
        return HttpResponse.json({ ok: true });
      }),
    );
    await setup().client.request('GET', '/v1/me');
    expect(header).toBe('Bearer a1');
  });

  it('refreshes once on 401 and retries the original request', async () => {
    const seen: string[] = [];
    server.use(
      http.get(`${BASE}/v1/me`, ({ request }) => {
        const auth = request.headers.get('Authorization') ?? '';
        seen.push(auth);
        return auth === 'Bearer a2' ? HttpResponse.json({ id: 1 }) : new HttpResponse(null, { status: 401 });
      }),
      http.post(`${BASE}/v1/auth/refresh`, () => HttpResponse.json({ access_token: 'a2', refresh_token: 'r2' })),
    );
    const { client, storage } = setup();
    await expect(client.request('GET', '/v1/me')).resolves.toEqual({ id: 1 });
    expect(seen).toEqual(['Bearer a1', 'Bearer a2']);
    expect(storage.get()).toEqual({ access: 'a2', refresh: 'r2' });
  });

  it('shares one refresh between concurrent 401s', async () => {
    let refreshCalls = 0;
    server.use(
      http.get(`${BASE}/v1/me`, ({ request }) =>
        request.headers.get('Authorization') === 'Bearer a2' ? HttpResponse.json({}) : new HttpResponse(null, { status: 401 }),
      ),
      http.post(`${BASE}/v1/auth/refresh`, async () => {
        refreshCalls += 1;
        await new Promise((resolve) => setTimeout(resolve, 20));
        return HttpResponse.json({ access_token: 'a2', refresh_token: 'r2' });
      }),
    );
    const { client } = setup();
    await Promise.all([client.request('GET', '/v1/me'), client.request('GET', '/v1/me')]);
    expect(refreshCalls).toBe(1);
  });

  it('clears storage and signals expiry when refresh fails', async () => {
    server.use(
      http.get(`${BASE}/v1/me`, () => new HttpResponse(null, { status: 401 })),
      http.post(`${BASE}/v1/auth/refresh`, () => new HttpResponse(null, { status: 401 })),
    );
    const { client, storage, onSessionExpired } = setup();
    await expect(client.request('GET', '/v1/me')).rejects.toMatchObject({ status: 401 });
    expect(storage.get()).toBeNull();
    expect(onSessionExpired).toHaveBeenCalledTimes(1);
  });

  it('serialises array query params and omits empty ones', async () => {
    let url = '';
    server.use(
      http.get(`${BASE}/v1/exercises`, ({ request }) => {
        url = request.url;
        return HttpResponse.json([]);
      }),
    );
    await setup().client.request('GET', '/v1/exercises', {
      query: { status: ['candidate', 'approved'], q: undefined, book: null, grade: 'g2' },
    });
    const params = new URL(url).searchParams;
    expect(params.getAll('status')).toEqual(['candidate', 'approved']);
    expect(params.has('q')).toBe(false);
    expect(params.has('book')).toBe(false);
    expect(params.get('grade')).toBe('g2');
  });

  it('exposes detail from error bodies', async () => {
    server.use(http.post(`${BASE}/v1/auth/login`, () => HttpResponse.json({ detail: 'bad creds' }, { status: 400 })));
    const error = await setup(null).client.request('POST', '/v1/auth/login', { body: {} }).catch((e: unknown) => e);
    expect(error).toBeInstanceOf(ApiError);
    expect(error).toMatchObject({ status: 400, detail: 'bad creds' });
  });

  it('turns network failures into ApiError with status 0', async () => {
    server.use(http.get(`${BASE}/v1/me`, () => HttpResponse.error()));
    await expect(setup().client.request('GET', '/v1/me')).rejects.toMatchObject({ status: 0 });
  });

  it('returns undefined on 204', async () => {
    server.use(http.delete(`${BASE}/v1/invites/1`, () => new HttpResponse(null, { status: 204 })));
    await expect(setup().client.request('DELETE', '/v1/invites/1')).resolves.toBeUndefined();
  });
});
