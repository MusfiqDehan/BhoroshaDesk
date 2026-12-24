export const API_URL =
  typeof window !== "undefined"
    ? process.env.NEXT_PUBLIC_API_URL || "http://localhost:8005"
    : process.env.INTERNAL_API_URL || process.env.NEXT_PUBLIC_API_URL || "http://localhost:8005";

export function getToken(): string | null {
  if (typeof window === "undefined") return null;
  return window.localStorage.getItem("bd_token");
}

export function setToken(token: string | null): void {
  if (typeof window === "undefined") return;
  if (token) window.localStorage.setItem("bd_token", token);
  else window.localStorage.removeItem("bd_token");
}

export function getActiveTenantSlug(): string | null {
  if (typeof window === "undefined") return null;
  return window.localStorage.getItem("bd_active_tenant");
}

export function setActiveTenantSlug(slug: string | null): void {
  if (typeof window === "undefined") return;
  if (slug) window.localStorage.setItem("bd_active_tenant", slug);
  else window.localStorage.removeItem("bd_active_tenant");
}

export async function apiFetch<T = any>(
  path: string,
  options: RequestInit & { tenantSlug?: string } = {}
): Promise<T> {
  const headers = new Headers(options.headers || {});
  const token = getToken();
  if (token && !headers.has("Authorization")) {
    headers.set("Authorization", `Bearer ${token}`);
  }
  const slug = options.tenantSlug || getActiveTenantSlug();
  if (slug && !headers.has("X-Tenant-Slug")) {
    headers.set("X-Tenant-Slug", slug);
  }
  if (options.body && !(options.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  const res = await fetch(`${API_URL}${path}`, {
    ...options,
    headers,
    credentials: "include",
  });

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
