"use client";

import React from "react";
import { useQuery } from "@tanstack/react-query";
import { AppShell } from "@/components/app-shell";
import { ReceiptStamp } from "@/components/ui/primitives";
import { apiFetch } from "@/lib/api";
import { useAuth } from "@/lib/auth";

export default function TenantAuditPage() {
  const auth = useAuth();
  const { data, isLoading } = useQuery({
    queryKey: ["tenant-audit", auth.activeTenantSlug],
    queryFn: () => apiFetch<{ data: any[] }>("/api/v1/tenants/current/audit?limit=100"),
    enabled: !auth.loading && Boolean(auth.user),
  });

  const logs = data?.data || [];

  return (
    <AppShell mode="tenant" title="Audit trail" subtitle="Immutable lineage for every decision & refund">
      <div className="overflow-x-auto rounded-[12px] border border-[var(--app-border)] bg-[var(--app-card)]">
        <table className="w-full text-left text-[13px]">
          <thead className="border-b border-[var(--app-border)] text-[var(--app-muted)]">
            <tr>
              <th className="px-4 py-3 font-medium">Action</th>
              <th className="px-4 py-3 font-medium">Actor</th>
              <th className="px-4 py-3 font-medium">Resource</th>
              <th className="px-4 py-3 font-medium">Stamp</th>
              <th className="px-4 py-3 font-medium">When</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-[var(--app-border)]">
            {isLoading ? (
              <tr><td colSpan={5} className="px-4 py-6 text-center text-[var(--app-muted)]">Loading...</td></tr>
            ) : logs.map((l: any) => (
              <tr key={l.id}>
                <td className="px-4 py-3 font-mono text-[var(--app-ink)]">{l.action}</td>
                <td className="px-4 py-3 text-[var(--app-secondary)]">{l.actor_type} · {l.actor_id}</td>
                <td className="px-4 py-3 font-mono text-[var(--app-secondary)]">{l.resource_id}</td>
                <td className="px-4 py-3">
                  <ReceiptStamp
                    text={`${l.policy_version_tag ? `pol:${l.policy_version_tag} · ` : ""}${l.latency_ms}ms · $${Number(l.cost_usd || 0).toFixed(4)}`}
                  />
                </td>
                <td className="px-4 py-3 font-mono text-[12px] text-[var(--app-muted)]">
                  {new Date(l.created_at).toLocaleString()}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </AppShell>
  );
}
