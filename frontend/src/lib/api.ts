const API_BASE = import.meta.env.VITE_API_BASE_URL ?? 'http://localhost:8000';

const ACCESS_KEY = 'sla.access_token';
const REFRESH_KEY = 'sla.refresh_token';

export class ApiError extends Error {
  constructor(public readonly status: number, public readonly detail: string) {
    super(detail);
    this.name = 'ApiError';
  }
}

export class AuthExpiredError extends Error {
  constructor() {
    super('Session expired');
    this.name = 'AuthExpiredError';
  }
}

/**
 * Token storage. Kept intentionally dumb — no session logic.
 * Lifecycle is managed by AuthContext.
 */
export const tokens = {
  get access(): string | null {
    return localStorage.getItem(ACCESS_KEY);
  },
  get refresh(): string | null {
    return localStorage.getItem(REFRESH_KEY);
  },
  set(access: string, refresh: string): void {
    localStorage.setItem(ACCESS_KEY, access);
    localStorage.setItem(REFRESH_KEY, refresh);
  },
  clear(): void {
    localStorage.removeItem(ACCESS_KEY);
    localStorage.removeItem(REFRESH_KEY);
  },
};

// Single-flight refresh — concurrent 401s share the same attempt.
let refreshInFlight: Promise<boolean> | null = null;

async function doRefresh(): Promise<boolean> {
  const refresh = tokens.refresh;
  if (!refresh) return false;
  try {
    const res = await fetch(`${API_BASE}/api/v1/auth/refresh`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ refresh_token: refresh }),
    });
    if (!res.ok) {
      tokens.clear();
      return false;
    }
    const data = (await res.json()) as { access_token: string; refresh_token: string };
    tokens.set(data.access_token, data.refresh_token);
    return true;
  } catch {
    tokens.clear();
    return false;
  }
}

function refreshOnce(): Promise<boolean> {
  if (refreshInFlight) return refreshInFlight;
  refreshInFlight = doRefresh().finally(() => {
    refreshInFlight = null;
  });
  return refreshInFlight;
}

interface RequestOptions {
  auth?: boolean;
  body?: unknown;
  method?: string;
  headers?: Record<string, string>;
}

async function request<T>(path: string, opts: RequestOptions = {}): Promise<T> {
  const { auth = true, body, method = 'GET', headers: extraHeaders = {} } = opts;

  const doFetch = async (): Promise<Response> => {
    const headers: Record<string, string> = { ...extraHeaders };
    if (body !== undefined) headers['Content-Type'] = 'application/json';
    if (auth) {
      const access = tokens.access;
      if (access) headers['Authorization'] = `Bearer ${access}`;
    }
    return fetch(`${API_BASE}${path}`, {
      method,
      headers,
      body: body !== undefined ? JSON.stringify(body) : undefined,
    });
  };

  let res = await doFetch();
  if (res.status === 401 && auth) {
    const ok = await refreshOnce();
    if (!ok) {
      window.dispatchEvent(new Event('auth:expired'));
      throw new AuthExpiredError();
    }
    res = await doFetch();
  }

  if (!res.ok) {
    let detail = res.statusText || `HTTP ${res.status}`;
    try {
      const parsed = await res.json();
      if (typeof parsed.detail === 'string') detail = parsed.detail;
      else if (parsed.detail) detail = JSON.stringify(parsed.detail);
    } catch {
      /* body not JSON — keep statusText */
    }
    throw new ApiError(res.status, detail);
  }

  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}

export const api = {
  get: <T>(path: string) => request<T>(path),
  post: <T>(path: string, body?: unknown) => request<T>(path, { method: 'POST', body }),
  patch: <T>(path: string, body?: unknown) => request<T>(path, { method: 'PATCH', body }),
  delete: <T = void>(path: string) => request<T>(path, { method: 'DELETE' }),
  postAuth: <T>(path: string, body?: unknown) =>
    request<T>(path, { method: 'POST', body, auth: false }),
  upload: async <T>(path: string, formData: FormData): Promise<T> => {
    const doFetch = async (): Promise<Response> => {
      const access = tokens.access;
      const headers: Record<string, string> = {};
      if (access) headers['Authorization'] = `Bearer ${access}`;
      return fetch(`${API_BASE}${path}`, { method: 'POST', headers, body: formData });
    };
    let res = await doFetch();
    if (res.status === 401) {
      const ok = await refreshOnce();
      if (!ok) {
        window.dispatchEvent(new Event('auth:expired'));
        throw new AuthExpiredError();
      }
      res = await doFetch();
    }
    if (!res.ok) {
      let detail = res.statusText;
      try {
        const parsed = await res.json();
        detail = typeof parsed.detail === 'string' ? parsed.detail : JSON.stringify(parsed.detail);
      } catch {
        /* noop */
      }
      throw new ApiError(res.status, detail);
    }
    return (await res.json()) as T;
  },
};