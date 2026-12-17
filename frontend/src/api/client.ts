// Access token lives in memory only; the refresh token is an HttpOnly cookie the page cannot read.
let accessToken: string | null = null;
let refreshing: Promise<boolean> | null = null;
let onSessionLost: () => void = () => {};

export class ApiError extends Error {
  status: number;
  code: string;
  constructor(status: number, code: string, message: string) {
    super(message);
    this.status = status;
    this.code = code;
  }
}

/** For the WebSocket handshake, which cannot send headers. */
export const socketToken = () => accessToken;

export const setSessionLostHandler = (handler: () => void) => { onSessionLost = handler; };

function raw(path: string, method: string, body?: unknown): Promise<Response> {
  const form = body instanceof FormData;
  const headers: Record<string, string> = { 'X-GovAsset-Client': 'web' };
  if (body !== undefined && !form) headers['Content-Type'] = 'application/json';
  if (accessToken) headers.Authorization = `Bearer ${accessToken}`;
  return fetch(`/api/v1${path}`, {
    method,
    headers,
    credentials: 'same-origin',
    body: body === undefined ? undefined : form ? body : JSON.stringify(body),
  }).catch(() => { throw new ApiError(0, 'network', 'Network error'); });
}

// Refresh tokens are single-use, so refreshes are serialized within and across tabs.
export function refresh(): Promise<boolean> {
  const run = async () => {
    const response = await raw('/auth/refresh', 'POST');
    // The body is read either way; an unread one keeps the request open.
    const data = await response.json().catch(() => null);
    accessToken = response.ok ? data.access_token : null;
    return response.ok;
  };
  refreshing ??= Promise.resolve(navigator.locks ? navigator.locks.request('govasset-refresh', run) : run())
    .then((ok) => ok as boolean)
    .finally(() => { refreshing = null; });
  return refreshing;
}

async function send(path: string, method: string, body?: unknown): Promise<Response> {
  let response = await raw(path, method, body);
  if (response.status === 401 && path !== '/auth/login') {
    if (await refresh()) response = await raw(path, method, body);
    else onSessionLost();
  }
  if (!response.ok) {
    const detail = (await response.json().catch(() => null))?.detail;
    throw new ApiError(response.status, detail?.code ?? 'generic', detail?.message ?? response.statusText);
  }
  return response;
}

export async function api<T>(path: string, method = 'GET', body?: unknown): Promise<T> {
  const response = await send(path, method, body);
  return (response.status === 204 ? undefined : await response.json()) as T;
}

/** Authenticated download: a plain link cannot carry the access token. */
export async function download(path: string, filename: string) {
  const url = URL.createObjectURL(await (await send(path, 'GET')).blob());
  const link = Object.assign(document.createElement('a'), { href: url, download: filename });
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export const blob = async (path: string) => (await send(path, 'GET')).blob();

export async function login(email: string, password: string) {
  accessToken = (await api<{ access_token: string }>('/auth/login', 'POST', { email, password })).access_token;
}

export async function logout() {
  await raw('/auth/logout', 'POST').catch(() => undefined);
  accessToken = null;
}

export function query(path: string, params: Record<string, string | number | boolean | undefined>) {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) if (value !== undefined && value !== '') search.set(key, String(value));
  return search.size ? `${path}?${search}` : path;
}
