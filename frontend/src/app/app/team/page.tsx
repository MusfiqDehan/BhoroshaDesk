"use client";

import React from "react";
import { useQuery } from "@tanstack/react-query";
import { AppShell } from "@/components/app-shell";
import { StatusDot } from "@/components/ui/primitives";
import { apiFetch } from "@/lib/api";
import { useAuth } from "@/lib/auth";

export default function TeamPage() {
  const auth = useAuth();
  const { data } = useQuery({
    queryKey: ["tenant-team", auth.activeTenantSlug],
    queryFn: () => apiFetch<{ data: any[] }>("/api/v1/tenants/current/team"),
    enabled: !auth.loading && Boolean(auth.user),
  });

  const members = data?.data || [];

  return (
    <AppShell mode="tenant" title="Brand team" subtitle="RBAC roles scoped strictly to this brand">
      <div className="overflow-x-auto rounded-[12px] border border-[var(--app-border)] bg-[var(--app-card)]">
        <table className="w-full text-left text-[13px]">
          <thead className="border-b border-[var(--app-border)] text-[var(--app-muted)]">
            <tr>
              <th className="px-4 py-3 font-medium">Name</th>
              <th className="px-4 py-3 font-medium">Email</th>
              <th className="px-4 py-3 font-medium">Roles</th>
              <th className="px-4 py-3 font-medium">Status</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-[var(--app-border)]">
            {members.map((m: any) => (
              <tr key={m.id}>
                <td className="px-4 py-3 font-medium">{m.full_name}</td>
                <td className="px-4 py-3 font-mono text-[var(--app-secondary)]">{m.email}</td>
                <td className="px-4 py-3 font-mono text-[var(--app-secondary)]">{(m.roles || []).join(", ")}</td>
                <td className="px-4 py-3">
                  <StatusDot tone={m.is_active ? "positive" : "negative"} label={m.is_active ? "Active" : "Disabled"} />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </AppShell>
  );
}
