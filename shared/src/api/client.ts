import type { ApiErrorBody, ApiResponse } from '../contracts/types';

/**
 * MediPick API client core (no platform APIs). Each UI supplies its own token store:
 * pharmacy web → localStorage; customer app → SecureStore / AsyncStorage.
 *
 *  - unwraps `{ success, data, meta }`; throws ApiError on `{ success: false }`
 *  - attaches `Authorization: Bearer <access>` (+ any extra headers, e.g. X-Pharmacy-Id)
 *  - on 401 runs ONE shared refresh (single flight), retries once, else AuthExpiredError
 *  - never logs bodies or tokens; the optional logger gets method, path, status and duration only
 */

type MaybePromise<T> = T | Promise<T>;

export interface TokenStore {
  getAccessToken(): MaybePromise<string | null>;
  getRefreshToken(): MaybePromise<string | null>;
  saveTokens(accessToken: string, refreshToken: string): MaybePromise<void>;
  clearTokens(): MaybePromise<void>;
}

export class ApiError extends Error {
  constructor(
    public readonly code: string,
    public readonly statusCode: number,
    message: string,
    public readonly fields?: Record<string, string>,
  ) {
    super(message);
    this.name = 'ApiError';
  }
}

export class AuthExpiredError extends Error {
  constructor(message = 'Your session has ended. Please sign in again.') {
    super(message);
    this.name = 'AuthExpiredError';
  }
}

/** Human-readable message for any thrown value (first field error if present). */
export function errorMessage(e: unknown, fallback = 'Something went wrong. Please try again.'): string {
  if (e instanceof ApiError) {
    const first = e.fields ? Object.values(e.fields)[0] : undefined;
    return first && e.code === 'VALIDATION_ERROR' ? `${e.message} ${first}` : e.message;
  }
  if (e instanceof AuthExpiredError) return e.message;
  if (e instanceof TypeError) return 'Cannot reach the MediPick server. Check your connection.';
  return fallback;
}

/** `http://host:8000` or `http://host:8000/api/v1` → `http://host:8000/api/v1` */
export function apiBaseUrl(raw: string): string {
  return raw.endsWith('/api/v1') ? raw : `${raw.replace(/\/+$/, '')}/api/v1`;
}

/** Query string from params, skipping empty values. */
export function qs(params: Record<string, string | number | boolean | undefined | null>): string {
  const s = new URLSearchParams();
  Object.entries(params).forEach(([k, v]) => {
    if (v !== undefined && v !== null && v !== '') s.set(k, String(v));
  });
  const out = s.toString();
  return out ? `?${out}` : '';
}

export interface RequestLogEntry {
  method: string;
  path: string;
  status: number;
  durationMs: number;
}

/**
 * One signed-in session: token store + single-flight refresh + expiry listeners.
 * Several clients (e.g. pharmacy and customer backends) can share one session.
 */
export interface AuthSession {
  readonly store: TokenStore;
  /** Exchange the refresh token for a new pair. Concurrent callers share one request. */
  refresh(): Promise<string>;
  /** Clear tokens and notify listeners (session can no longer be refreshed). */
  expire(): Promise<void>;
  onExpired(listener: () => void): () => void;
}

export function createAuthSession(opts: {
  store: TokenStore;
  /** Full URL of POST /auth/token/refresh on the backend that issued the tokens. */
  refreshUrl: string;
  fetchImpl?: typeof fetch;
}): AuthSession {
  const doFetch = opts.fetchImpl ?? ((...a: Parameters<typeof fetch>) => fetch(...a));
  const listeners = new Set<() => void>();
  let inFlight: Promise<string> | null = null;

  const session: AuthSession = {
    store: opts.store,
    refresh() {
      if (inFlight) return inFlight;
      inFlight = (async () => {
        const refreshToken = await opts.store.getRefreshToken();
        if (!refreshToken) throw new AuthExpiredError();
        const res = await doFetch(opts.refreshUrl, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ refreshToken }),
        });
        if (!res.ok) throw new AuthExpiredError();
        const body = (await res.json()) as ApiResponse<{ accessToken: string; refreshToken: string }>;
        await opts.store.saveTokens(body.data.accessToken, body.data.refreshToken);
        return body.data.accessToken;
      })().finally(() => {
        inFlight = null;
      });
      return inFlight;
    },
    async expire() {
      await opts.store.clearTokens();
      listeners.forEach((l) => l());
    },
    onExpired(listener) {
      listeners.add(listener);
      return () => listeners.delete(listener);
    },
  };
  return session;
}

export interface ApiClientOptions {
  baseUrl: string;
  session: AuthSession;
  /** Extra headers per request (e.g. the active branch's X-Pharmacy-Id). */
  headers?: () => MaybePromise<Record<string, string>>;
  /** Development-only request log (method, path, status, duration — never bodies). */
  log?: (entry: RequestLogEntry) => void;
  fetchImpl?: typeof fetch;
}

export interface ApiClient {
  request<T>(path: string, init?: RequestInit): Promise<ApiResponse<T>>;
  get<T>(path: string): Promise<ApiResponse<T>>;
  post<T>(path: string, body?: unknown): Promise<ApiResponse<T>>;
  put<T>(path: string, body?: unknown): Promise<ApiResponse<T>>;
  patch<T>(path: string, body?: unknown): Promise<ApiResponse<T>>;
  delete<T>(path: string): Promise<ApiResponse<T>>;
}

const isFormData = (b: unknown) => typeof FormData !== 'undefined' && b instanceof FormData;
const encode = (b?: unknown): BodyInit | undefined =>
  isFormData(b) ? (b as BodyInit) : b != null ? JSON.stringify(b) : undefined;

export function createApiClient(opts: ApiClientOptions): ApiClient {
  const doFetch = opts.fetchImpl ?? ((...a: Parameters<typeof fetch>) => fetch(...a));

  async function request<T>(path: string, init: RequestInit = {}, isRetry = false): Promise<ApiResponse<T>> {
    const started = Date.now();
    const method = (init.method ?? 'GET').toUpperCase();
    const headers: Record<string, string> = {
      ...(isFormData(init.body) ? {} : { 'Content-Type': 'application/json' }),
      ...(opts.headers ? await opts.headers() : {}),
      ...(init.headers as Record<string, string> | undefined),
    };
    const token = await opts.session.store.getAccessToken();
    if (token) headers.Authorization = `Bearer ${token}`;

    const res = await doFetch(`${opts.baseUrl}${path}`, { ...init, headers });
    opts.log?.({ method, path, status: res.status, durationMs: Date.now() - started });

    if (res.status === 401 && !isRetry && (await opts.session.store.getRefreshToken())) {
      try {
        await opts.session.refresh();
      } catch {
        await opts.session.expire();
        throw new AuthExpiredError();
      }
      return request<T>(path, init, true);
    }

    let body: ApiResponse<T> | ApiErrorBody;
    try {
      body = await res.json();
    } catch {
      throw new ApiError('PARSE_ERROR', res.status, 'Failed to read the server response.');
    }

    if (!res.ok || !body.success) {
      const err = body as ApiErrorBody;
      if (res.status === 401) await opts.session.expire();
      throw new ApiError(err.error ?? 'UNKNOWN_ERROR', res.status, err.message ?? 'Unexpected error.', err.fields);
    }
    return body as ApiResponse<T>;
  }

  return {
    request: (path, init) => request(path, init),
    get: (p) => request(p, { method: 'GET' }),
    post: (p, b) => request(p, { method: 'POST', body: encode(b) }),
    put: (p, b) => request(p, { method: 'PUT', body: encode(b) }),
    patch: (p, b) => request(p, { method: 'PATCH', body: encode(b) }),
    delete: (p) => request(p, { method: 'DELETE' }),
  };
}
