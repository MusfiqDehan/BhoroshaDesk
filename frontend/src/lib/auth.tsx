"use client";

import React, { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import { apiFetch, getActiveTenantSlug, getToken, setActiveTenantSlug, setToken } from "./api";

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
  refresh: () => Promise<void>;
  logout: () => Promise<void>;
}

const AuthContext = createContext<AuthState | null>(null);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [loading, setLoading] = useState(true);
  const [data, setData] = useState<any>(null);
  const [activeTenantSlug, setSlugState] = useState<string>("aurora");

  const refresh = useCallback(async () => {
    if (!getToken()) {
      setData(null);
      setLoading(false);
      return;
    }
    try {
      const res = await apiFetch<{ data: any }>("/api/v1/auth/me");
      const me = res.data;
      setData(me);
      const saved = getActiveTenantSlug();
      if (me.user?.is_platform_admin) {
        const next = saved || me.accessible_tenants?.[0]?.slug || "aurora";
        setSlugState(next);
        setActiveTenantSlug(next);
      } else if (me.tenant?.slug) {
        setSlugState(me.tenant.slug);
        setActiveTenantSlug(me.tenant.slug);
      }
    } catch {
      setToken(null);
      setData(null);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    let active = true;
    async function hydrate() {
      if (!getToken()) {
        if (active) {
          setData(null);
          setLoading(false);
        }
        return;
      }
      try {
        const res = await apiFetch<{ data: any }>("/api/v1/auth/me");
        if (!active) return;
        const me = res.data;
        setData(me);
        const saved = getActiveTenantSlug();
        if (me.user?.is_platform_admin) {
          const next = saved || me.accessible_tenants?.[0]?.slug || "aurora";
          setSlugState(next);
          setActiveTenantSlug(next);
        } else if (me.tenant?.slug) {
          setSlugState(me.tenant.slug);
          setActiveTenantSlug(me.tenant.slug);
        }
      } catch {
        if (!active) return;
        setToken(null);
        setData(null);
      } finally {
        if (active) setLoading(false);
      }
    }
    void hydrate();
    return () => {
      active = false;
    };
  }, []);

  const switchTenant = useCallback((slug: string) => {
    setSlugState(slug);
    setActiveTenantSlug(slug);
  }, []);

  const logout = useCallback(async () => {
    try {
      await apiFetch("/api/v1/auth/logout", { method: "POST" });
    } catch {
      // ignore
    }
    setToken(null);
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
