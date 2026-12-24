"use client";

import React from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { AppShell } from "@/components/app-shell";
import { apiFetch } from "@/lib/api";
import { useAuth } from "@/lib/auth";

export default function PlatformFeaturesPage() {
  const auth = useAuth();
  const qc = useQueryClient();

  const { data, isLoading } = useQuery({
    queryKey: ["platform-features"],
    queryFn: () => apiFetch<{ data: any }>("/api/v1/platform/features"),
    enabled: !auth.loading && Boolean(auth.user),
  });

  const globalMut = useMutation({
    mutationFn: ({ id, global_enabled }: { id: string; global_enabled: boolean }) =>
      apiFetch(`/api/v1/platform/features/${id}/global`, {
        method: "PATCH",
        body: JSON.stringify({ global_enabled }),
      }),
    onSuccess: () => {
      toast.success("Global feature flag updated");
      qc.invalidateQueries({ queryKey: ["platform-features"] });
    },
  });

  const tenantMut = useMutation({
    mutationFn: ({ id, tenant_id, enabled }: { id: string; tenant_id: string; enabled: boolean | null }) =>
      apiFetch(`/api/v1/platform/features/${id}/tenant`, {
        method: "PATCH",
        body: JSON.stringify({ tenant_id, enabled, reason: "Platform admin override" }),
      }),
    onSuccess: () => {
      toast.success("Brand override saved");
      qc.invalidateQueries({ queryKey: ["platform-features"] });
    },
  });

  const features = data?.data?.features || [];
  const tenants = data?.data?.tenants || [];

  return (
    <AppShell
      mode="platform"
      title="Feature flags"
      subtitle="4-layer control: Global -> Plan -> Brand Override -> Role RBAC"
    >
      <div className="overflow-x-auto rounded-[12px] border border-[var(--app-border)] bg-[var(--app-card)]">
        <table className="w-full text-left text-[13px]">
          <thead className="border-b border-[var(--app-border)] text-[var(--app-muted)]">
            <tr>
              <th className="px-4 py-3 font-medium">Feature</th>
              <th className="px-4 py-3 font-medium text-center">Global</th>
              {tenants.map((t: any) => (
                <th key={t.id} className="px-4 py-3 font-medium text-center">{t.name}</th>
              ))}
            </tr>
          </thead>
          <tbody className="divide-y divide-[var(--app-border)]">
            {isLoading ? (
              <tr><td colSpan={5} className="px-4 py-6 text-center text-[var(--app-muted)]">Loading...</td></tr>
            ) : features.map((f: any) => (
              <tr key={f.id}>
                <td className="px-4 py-3">
                  <p className="font-medium text-[var(--app-ink)]">{f.name}</p>
                  <p className="font-mono text-[12px] text-[var(--app-secondary)]">{f.key}</p>
                </td>
                <td className="px-4 py-3 text-center">
                  <button
                    type="button"
                    onClick={() => globalMut.mutate({ id: f.id, global_enabled: !f.global_enabled })}
                    className={`h-8 rounded-[6px] border px-3 font-mono text-[12px] font-medium ${
                      f.global_enabled
                        ? "border-[var(--accent)]/40 bg-[var(--accent-soft)] text-[var(--accent-text)]"
                        : "border-[var(--app-border)] bg-[var(--app-raised)] text-[var(--app-secondary)]"
                    }`}
                  >
                    {f.global_enabled ? "ON" : "OFF"}
                  </button>
                </td>
                {tenants.map((t: any) => {
                  const ov = f.tenant_overrides?.[t.id];
                  const label = ov === null || ov === undefined ? "Inherit" : ov ? "Force ON" : "Force OFF";
                  const nextVal = ov === null || ov === undefined ? false : ov === false ? true : null;
                  return (
                    <td key={t.id} className="px-4 py-3 text-center">
                      <button
                        type="button"
                        onClick={() => tenantMut.mutate({ id: f.id, tenant_id: t.id, enabled: nextVal })}
                        className="h-8 rounded-[6px] border border-[var(--app-border)] bg-[var(--app-bg)] px-3 font-mono text-[12px] font-medium text-[var(--app-secondary)] hover:bg-[var(--app-raised)] hover:text-[var(--app-ink)]"
                      >
                        {label}
                      </button>
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </AppShell>
  );
}
