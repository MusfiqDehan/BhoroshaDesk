"use client";

import React from "react";
import { useQuery } from "@tanstack/react-query";
import { AppShell } from "@/components/app-shell";
import { apiFetch } from "@/lib/api";
import { useAuth } from "@/lib/auth";

export default function PlatformRbacPage() {
  const auth = useAuth();
  const { data } = useQuery({
    queryKey: ["platform-rbac"],
    queryFn: () => apiFetch<{ data: any }>("/api/v1/platform/rbac"),
    enabled: !auth.loading && Boolean(auth.user),
  });

  const roles = data?.data?.roles || [];

  return (
    <AppShell mode="platform" title="RBAC matrix" subtitle="Platform and brand-scoped roles & permissions">
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        {roles.map((r: any) => (
          <div key={r.id} className="rounded-[12px] border border-[var(--app-border)] bg-[var(--app-card)] p-5">
            <div className="flex items-center justify-between">
              <h3 className="text-[15px] font-medium">{r.name}</h3>
              <span className="font-mono text-[12px] text-[var(--app-secondary)]">
                {r.scope} · {r.code}
              </span>
            </div>
            <p className="mt-1 text-[13px] text-[var(--app-secondary)]">{r.description}</p>
            <div className="mt-3 flex flex-wrap gap-1.5">
              {(r.permissions || []).map((p: string) => (
                <span
                  key={p}
                  className="rounded-[6px] border border-[var(--app-border)] bg-[var(--app-raised)] px-2.5 py-0.5 font-mono text-[12px] font-medium text-[var(--app-secondary)]"
                >
                  {p}
                </span>
              ))}
            </div>
          </div>
        ))}
      </div>
    </AppShell>
  );
}
