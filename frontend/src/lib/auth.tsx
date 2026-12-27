"use client";

import React, { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";
import { toast } from "sonner";
import {
  TOKEN_KEY,
  apiFetch,
  clearAuthTokens,
  getActiveTenantSlug,
  getRefreshToken,
  getToken,
  isAccessTokenExpiringSoon,
  refreshAccessToken,
  setActiveTenantSlug,
  subscribeAuthCleared,
} from "./api";

export interface AuthState {
  loading: boolean;
  user: {
    id: string;
    email: string;
    full_name: string;
    is_platform_user: boolean;
    is_platform_admin: boolean;
    tenant_id: string | null;
    branch_ids: string[];
  } | null;
  roles: string[];
  permissions: string[];
  tenant: {
    id: string;
    slug: string;
    name: string;
    subdomain: string;
    auto_refund_limit_bdt: number;
  } | null;
  accessible_tenants: { id: string; slug: string; name: string; subdomain: string; status?: string }[];
  activeTenantSlug: string;
  features: Record<string, { enabled: boolean; tenant_enabled: boolean; name: string }>;
  hasPermission: (perm: string) => boolean;
  hasFeature: (key: string) => boolean;
  switchTenant: (slug: string) => void;
  hydrateFromSession: (me: any) => void;
  refresh: () => Promise<void>;
  logout: () => Promise<void>;
}

const AuthContext = createContext<AuthState | null>(null);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [loading, setLoading] = useState(true);
  const [data, setData] = useState<any>(null);
  const [activeTenantSlug, setSlugState] = useState<string>("");
  const expiredToastShownRef = useRef(false);

  const applyMe = useCallback((me: any) => {
    expiredToastShownRef.current = false;
    setData(me);
    const saved = getActiveTenantSlug();
    if (me.user?.is_platform_admin) {
      const next = saved || me.accessible_tenants?.[0]?.slug || "";
      setSlugState(next);
      setActiveTenantSlug(next || null);
    } else if (me.tenant?.slug) {
      setSlugState(me.tenant.slug);
      setActiveTenantSlug(me.tenant.slug);
    } else {
      setSlugState("");
      setActiveTenantSlug(null);
    }
  }, []);

  const hydrateFromSession = useCallback(
    (me: any) => {
      applyMe(me);
      setLoading(false);
    },
    [applyMe]
  );

  const refresh = useCallback(async () => {
    if (!getToken() && !getRefreshToken()) {
      setData(null);
      setLoading(false);
      return;
    }
    try {
      const res = await apiFetch<{ data: any }>("/api/v1/auth/me");
      applyMe(res.data);
    } catch {
      clearAuthTokens();
      setData(null);
    } finally {
      setLoading(false);
    }
  }, [applyMe]);

  useEffect(() => {
    let active = true;
    async function hydrate() {
      if (!getToken() && !getRefreshToken()) {
        if (active) {
          setData(null);
          setLoading(false);
        }
        return;
      }
      try {
        const res = await apiFetch<{ data: any }>("/api/v1/auth/me");
        if (!active) return;
        applyMe(res.data);
      } catch {
        if (!active) return;
        clearAuthTokens();
        setData(null);
      } finally {
        if (active) setLoading(false);
      }
    }
    void hydrate();

    const unsubscribe = subscribeAuthCleared((reason) => {
      if (!active) return;
      setData(null);
      if (reason === "expired" && !expiredToastShownRef.current) {
        expiredToastShownRef.current = true;
        toast.error("Your session expired. Please sign in again.");
      }
    });

    const onStorage = (e: StorageEvent) => {
      if (e.key === TOKEN_KEY && !e.newValue && !getRefreshToken()) {
        setData(null);
      } else if (e.key === TOKEN_KEY && e.newValue && !e.oldValue) {
        void hydrate();
      }
    };
    window.addEventListener("storage", onStorage);

    const interval = window.setInterval(() => {
      if (document.visibilityState === "visible" && getRefreshToken() && isAccessTokenExpiringSoon(120)) {
        void refreshAccessToken();
      }
    }, 60_000);

    return () => {
      active = false;
      unsubscribe();
      window.removeEventListener("storage", onStorage);
      window.clearInterval(interval);
    };
  }, [applyMe]);

  const switchTenant = useCallback(
    (slug: string) => {
      if (!data?.user?.is_platform_admin) return;
      setSlugState(slug);
      setActiveTenantSlug(slug);
    },
    [data?.user?.is_platform_admin]
  );

  const logout = useCallback(async () => {
    const rt = getRefreshToken();
    try {
      await apiFetch("/api/v1/auth/logout", {
        method: "POST",
        body: JSON.stringify(rt ? { refresh_token: rt } : {}),
      });
    } catch {
      // ignore network error during sign-out
    }
    clearAuthTokens("logout");
    setActiveTenantSlug(null);
    setData(null);
  }, []);

  const permissions = useMemo<string[]>(() => data?.permissions || [], [data?.permissions]);
  const roles = useMemo<string[]>(() => data?.roles || [], [data?.roles]);
  const features = useMemo<Record<string, { enabled: boolean; tenant_enabled: boolean; name: string }>>(
    () => data?.features || {},
    [data?.features]
  );

  const hasPermission = useCallback(
    (perm: string) => roles.includes("platform_admin") || permissions.includes(perm),
    [roles, permissions]
  );

  const hasFeature = useCallback(
    (key: string) => {
      if (data?.user?.is_platform_admin) return true;
      const entry = features[key];
      return entry ? Boolean(entry.tenant_enabled) : true;
    },
    [data, features]
  );

  return (
    <AuthContext.Provider
      value={{
        loading,
        user: data?.user || null,
        roles,
        permissions,
        tenant: data?.tenant || null,
        accessible_tenants: data?.accessible_tenants || [],
        activeTenantSlug,
        features,
        hasPermission,
        hasFeature,
        switchTenant,
        hydrateFromSession,
        refresh,
        logout,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}
