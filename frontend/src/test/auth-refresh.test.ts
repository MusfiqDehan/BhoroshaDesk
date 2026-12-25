import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import {
  apiFetch,
  clearAuthTokens,
  getRefreshToken,
  getToken,
  setAuthTokens,
} from "@/lib/api";

function makeJwtWithExp(expOffsetSec: number): string {
  const header = btoa(JSON.stringify({ alg: "HS256", typ: "JWT" }));
  const payload = btoa(
    JSON.stringify({ sub: "user-1", type: "access", exp: Math.floor(Date.now() / 1000) + expOffsetSec })
  );
  return `${header}.${payload}.sig`;
}

describe("apiFetch single-flight refresh token renewal", () => {
  beforeEach(() => {
    window.localStorage.clear();
  });

  afterEach(() => {
    vi.restoreAllMocks();
    clearAuthTokens();
  });

  it("deduplicates concurrent 401 responses into one refresh call and retries all requests", async () => {
    const validInitial = makeJwtWithExp(600);
    const freshAccess = makeJwtWithExp(1800);
    setAuthTokens({
      access_token: validInitial,
      refresh_token: "rt-old",
      expires_in: 600,
    });

    let refreshCalls = 0;
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url.endsWith("/api/v1/auth/refresh")) {
        refreshCalls += 1;
        await new Promise((r) => setTimeout(r, 25));
        return new Response(
          JSON.stringify({
            success: true,
            data: { access_token: freshAccess, refresh_token: "rt-new", expires_in: 1800 },
          }),
          { status: 200, headers: { "Content-Type": "application/json" } }
        );
      }

      const authHeader = new Headers(init?.headers).get("Authorization");
      if (authHeader === `Bearer ${freshAccess}`) {
        return new Response(JSON.stringify({ success: true, data: { url } }), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        });
      }
      return new Response(JSON.stringify({ detail: "Expired" }), {
        status: 401,
        headers: { "Content-Type": "application/json" },
      });
    });

    vi.stubGlobal("fetch", fetchMock);

    const results = await Promise.all([
      apiFetch("/api/v1/tenants/current/orders?limit=10"),
      apiFetch("/api/v1/tenants/current/refunds?limit=10"),
      apiFetch("/api/v1/tenants/current/audit?limit=10"),
    ]);

    expect(refreshCalls).toBe(1);
    expect(results).toHaveLength(3);
    expect(getToken()).toBe(freshAccess);
    expect(getRefreshToken()).toBe("rt-new");
  });
});
