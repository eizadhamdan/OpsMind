/* Thin fetch client: JWT auth, tenant header, JSON helpers. */
const TOKEN_KEY = "opsmind.access";
const REFRESH_KEY = "opsmind.refresh";

export const auth = {
  get token() {
    return localStorage.getItem(TOKEN_KEY);
  },
  set(access: string, refresh: string) {
    localStorage.setItem(TOKEN_KEY, access);
    localStorage.setItem(REFRESH_KEY, refresh);
  },
  clear() {
    localStorage.removeItem(TOKEN_KEY);
    localStorage.removeItem(REFRESH_KEY);
  },
};

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

async function refresh(): Promise<boolean> {
  const r = localStorage.getItem(REFRESH_KEY);
  if (!r) return false;
  const res = await fetch("/api/auth/refresh/", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ refresh: r }),
  });
  if (!res.ok) return false;
  const data = await res.json();
  localStorage.setItem(TOKEN_KEY, data.access);
  return true;
}

export async function api<T = any>(path: string, opts: RequestInit & { json?: unknown } = {}, retry = true): Promise<T> {
  const headers: Record<string, string> = { ...(opts.headers as Record<string, string>) };
  if (auth.token) headers.Authorization = `Bearer ${auth.token}`;
  let body = opts.body;
  if (opts.json !== undefined) {
    headers["Content-Type"] = "application/json";
    body = JSON.stringify(opts.json);
  }
  const res = await fetch(`/api${path}`, { ...opts, headers, body });
  if (res.status === 401 && retry && (await refresh())) return api<T>(path, opts, false);
  if (res.status === 401) {
    auth.clear();
    if (!location.pathname.startsWith("/login")) location.href = "/login";
  }
  if (!res.ok) {
    let msg = res.statusText;
    try {
      msg = (await res.json()).detail ?? msg;
    } catch {
      /* ignore */
    }
    throw new ApiError(res.status, msg);
  }
  if (res.status === 204) return undefined as T;
  return res.json();
}

export const get = <T = any>(p: string) => api<T>(p);
export const post = <T = any>(p: string, json?: unknown) => api<T>(p, { method: "POST", json: json ?? {} });
export const put = <T = any>(p: string, json?: unknown) => api<T>(p, { method: "PUT", json });
export const del = <T = any>(p: string) => api<T>(p, { method: "DELETE" });

/** URL for stored artifacts (page images) usable in <img src>. */
export const fileUrl = (key?: string) => (key ? `/api/files/${key}?token=${auth.token ?? ""}` : "");

/** Unwrap DRF pagination. */
export const rows = <T = any>(data: any): T[] => (Array.isArray(data) ? data : data?.results ?? []);
