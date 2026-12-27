import { getBrowserSubdomainSlug } from "./subdomain";

export const API_URL =
  typeof window !== "undefined"
    ? process.env.NEXT_PUBLIC_API_URL || "http://localhost:8005"
    : process.env.INTERNAL_API_URL || process.env.NEXT_PUBLIC_API_URL || "http://localhost:8005";

export const TOKEN_KEY = "bd_token";
export const REFRESH_TOKEN_KEY = "bd_refresh_token";
export const TOKEN_EXP_KEY = "bd_token_exp";
export const ACTIVE_TENANT_KEY = "bd_active_tenant";

export interface PaginationMeta {
  limit: number;
  count: number;
  total: number;
  has_next: boolean;
  has_prev: boolean;
  next_cursor: string | null;
  prev_cursor: string | null;
  [key: string]: any;
}

export interface ApiEnvelope<T = any> {
  success: boolean;
  data: T;
  meta: {
    request_id: string;
    timestamp: string;
    pagination?: PaginationMeta;
  };
  error: { code: string; message: string; details?: any } | null;
}

type AuthClearedListener = (reason: "expired" | "logout") => void;
const authClearedListeners = new Set<AuthClearedListener>();

export function subscribeAuthCleared(listener: AuthClearedListener): () => void {
  authClearedListeners.add(listener);
  return () => {
    authClearedListeners.delete(listener);
  };
}

function notifyAuthCleared(reason: "expired" | "logout") {
  authClearedListeners.forEach((cb) => {
    try {
      cb(reason);
    } catch {
      // ignore listener errors
    }
  });
}

export function getToken(): string | null {
  if (typeof window === "undefined") return null;
  return window.localStorage.getItem(TOKEN_KEY);
}

export function getRefreshToken(): string | null {
  if (typeof window === "undefined") return null;
  return window.localStorage.getItem(REFRESH_TOKEN_KEY);
}

export function getTokenExpiresAt(): number | null {
  if (typeof window === "undefined") return null;
  const raw = window.localStorage.getItem(TOKEN_EXP_KEY);
  if (!raw) return null;
  const num = Number(raw);
  return Number.isFinite(num) ? num : null;
}

export function setToken(token: string | null): void {
  if (typeof window === "undefined") return;
  if (token) window.localStorage.setItem(TOKEN_KEY, token);
  else {
    window.localStorage.removeItem(TOKEN_KEY);
    window.localStorage.removeItem(TOKEN_EXP_KEY);
  }
}

export function setAuthTokens(tokens: {
  access_token: string;
  refresh_token?: string | null;
  expires_in?: number | null;
}): void {
  if (typeof window === "undefined") return;
  window.localStorage.setItem(TOKEN_KEY, tokens.access_token);
  if (tokens.refresh_token) {
    window.localStorage.setItem(REFRESH_TOKEN_KEY, tokens.refresh_token);
  }
  if (typeof tokens.expires_in === "number" && tokens.expires_in > 0) {
    window.localStorage.setItem(TOKEN_EXP_KEY, String(Date.now() + tokens.expires_in * 1000));
  } else {
    const exp = decodeJwtExpMs(tokens.access_token);
    if (exp) window.localStorage.setItem(TOKEN_EXP_KEY, String(exp));
  }
}

export function clearAuthTokens(reason?: "expired" | "logout"): void {
  if (typeof window === "undefined") return;
  window.localStorage.removeItem(TOKEN_KEY);
  window.localStorage.removeItem(REFRESH_TOKEN_KEY);
  window.localStorage.removeItem(TOKEN_EXP_KEY);
  window.localStorage.removeItem(ACTIVE_TENANT_KEY);
  if (reason) notifyAuthCleared(reason);
}

export function decodeJwtExpMs(token: string | null): number | null {
  if (!token) return null;
  try {
    const parts = token.split(".");
    if (parts.length < 2) return null;
    const b64 = parts[1].replace(/-/g, "+").replace(/_/g, "/");
    const padded = b64 + "=".repeat((4 - (b64.length % 4)) % 4);
    const json = JSON.parse(atob(padded));
    return typeof json?.exp === "number" ? json.exp * 1000 : null;
  } catch {
    return null;
  }
}

export function isAccessTokenExpiringSoon(bufferSec = 60): boolean {
  const expMs = getTokenExpiresAt() ?? decodeJwtExpMs(getToken());
  if (!expMs) return false;
  return expMs - Date.now() <= bufferSec * 1000;
}

export function getActiveTenantSlug(): string | null {
  if (typeof window === "undefined") return null;
  return window.localStorage.getItem(ACTIVE_TENANT_KEY);
}

export function setActiveTenantSlug(slug: string | null): void {
  if (typeof window === "undefined") return;
  if (slug) window.localStorage.setItem(ACTIVE_TENANT_KEY, slug);
  else window.localStorage.removeItem(ACTIVE_TENANT_KEY);
}

const SKIP_REFRESH_PATHS = [
  "/api/v1/auth/login",
  "/api/v1/auth/refresh",
  "/api/v1/auth/logout",
  "/api/v1/auth/tenant-context",
];
const SKIP_TENANT_HEADER_PATHS = [
  "/api/v1/auth/login",
  "/api/v1/auth/refresh",
  "/api/v1/auth/logout",
  "/api/v1/auth/tenant-context",
  "/api/v1/auth/me",
  "/api/v1/public/",
];

let refreshPromise: Promise<string | null> | null = null;

/** Single-flight token refresh: concurrent 401s share exactly one POST /auth/refresh request. */
export async function refreshAccessToken(): Promise<string | null> {
  if (typeof window === "undefined") return null;
  if (refreshPromise) return refreshPromise;

  const rt = getRefreshToken();
  refreshPromise = (async () => {
    try {
      const res = await fetch(`${API_URL}/api/v1/auth/refresh`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        credentials: "include",
        body: JSON.stringify(rt ? { refresh_token: rt } : {}),
      });
      if (!res.ok) {
        clearAuthTokens("expired");
        return null;
      }
      const json = await res.json().catch(() => null);
      const accessToken = json?.data?.access_token;
      if (!accessToken) {
        clearAuthTokens("expired");
        return null;
      }
      setAuthTokens({
        access_token: accessToken,
        refresh_token: json?.data?.refresh_token || null,
        expires_in: json?.data?.expires_in ?? null,
      });
      return accessToken;
    } catch {
      return null;
    } finally {
      refreshPromise = null;
    }
  })();

  return refreshPromise;
}

export async function apiFetch<T = any>(
  path: string,
  options: RequestInit & { tenantSlug?: string; _retried?: boolean } = {}
): Promise<T> {
  const { tenantSlug, _retried = false, ...fetchOpts } = options;
  const shouldAttemptAuthRefresh = !SKIP_REFRESH_PATHS.some((p) => path.startsWith(p));

  if (
    shouldAttemptAuthRefresh &&
    !_retried &&
    typeof window !== "undefined" &&
    getRefreshToken() &&
    (!getToken() || isAccessTokenExpiringSoon(60))
  ) {
    await refreshAccessToken();
  }

  const headers = new Headers(fetchOpts.headers || {});
  const token = getToken();
  if (token && !headers.has("Authorization")) {
    headers.set("Authorization", `Bearer ${token}`);
  }
  const shouldAttachTenantHeader = !SKIP_TENANT_HEADER_PATHS.some((p) => path.startsWith(p));
  const slug = tenantSlug || getBrowserSubdomainSlug() || getActiveTenantSlug();
  if (shouldAttachTenantHeader && slug && !headers.has("X-Tenant-Slug")) {
    headers.set("X-Tenant-Slug", slug);
  }
  if (fetchOpts.body && !(fetchOpts.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  const res = await fetch(`${API_URL}${path}`, {
    ...fetchOpts,
    headers,
    credentials: "include",
  });

  if (res.status === 401 && shouldAttemptAuthRefresh && !_retried && typeof window !== "undefined") {
    const hadSession = Boolean(getToken() || getRefreshToken());
    if (hadSession) {
      const nextToken = await refreshAccessToken();
      if (nextToken) {
        const retryHeaders = new Headers(fetchOpts.headers || {});
        retryHeaders.set("Authorization", `Bearer ${nextToken}`);
        return apiFetch<T>(path, {
          ...fetchOpts,
          headers: retryHeaders,
          tenantSlug,
          _retried: true,
        });
      }
    }
  }

  const json = await res.json().catch(() => ({}));
  if (!res.ok) {
    const message =
      json?.error?.message || json?.detail || json?.message || `Request failed (${res.status})`;
    const err = new Error(message) as Error & { status?: number; code?: string };
    err.status = res.status;
    err.code = json?.error?.code;
    throw err;
  }
  return json as T;
}

export function formatBDT(amount: number): string {
  return `BDT ${Number(amount || 0).toLocaleString("en-US")}`;
}

export function formatUSD(amount: number): string {
  return `$${Number(amount || 0).toFixed(4)}`;
}
