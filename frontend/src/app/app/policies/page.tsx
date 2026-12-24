"use client";

import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { AppShell } from "@/components/app-shell";
import { ReceiptStamp } from "@/components/ui/primitives";
import { apiFetch } from "@/lib/api";
import { useAuth } from "@/lib/auth";

export default function PoliciesPage() {
  const auth = useAuth();
  const qc = useQueryClient();
  const [title, setTitle] = useState("");
  const [contentMd, setContentMd] = useState("");
  const [effectiveFrom, setEffectiveFrom] = useState(() => new Date().toISOString().slice(0, 16));

  const { data } = useQuery({
    queryKey: ["tenant-policies", auth.activeTenantSlug],
    queryFn: () => apiFetch<{ data: any[] }>("/api/v1/tenants/current/policies"),
    enabled: !auth.loading && Boolean(auth.user),
  });

  const publishMut = useMutation({
    mutationFn: () =>
      apiFetch("/api/v1/tenants/current/policies", {
        method: "POST",
        body: JSON.stringify({
          title,
          content_md: contentMd,
          effective_from: new Date(effectiveFrom).toISOString(),
          structured_rules: {},
        }),
      }),
    onSuccess: (res: any) => {
      toast.success(`Published ${res.data.version_tag} — active without redeploy`);
      setTitle("");
      setContentMd("");
      qc.invalidateQueries({ queryKey: ["tenant-policies"] });
    },
    onError: (err: any) => toast.error(err.message),
  });

  const policies = data?.data || [];

  return (
    <AppShell mode="tenant" title="Brand policies" subtitle="Versioned with effective dates — zero redeploy">
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        <div className="lg:col-span-7 space-y-4">
          {policies.map((p: any) => (
            <div key={p.id} className="rounded-[12px] border border-[var(--app-border)] bg-[var(--app-card)] p-5">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h2 className="text-[15px] font-medium">{p.title}</h2>
                <ReceiptStamp text={`${p.version_tag} · sha:${p.checksum.slice(0, 8)}`} />
              </div>
              <p className="mt-1 font-mono text-[12px] text-[var(--app-muted)]">
                Effective from {new Date(p.effective_from).toUTCString()}
              </p>
              <pre className="mt-3 whitespace-pre-wrap rounded-[8px] bg-[var(--app-raised)] p-3.5 font-sans text-[13px] leading-6 text-[var(--app-secondary)]">
                {p.content_md}
              </pre>
            </div>
          ))}
        </div>

        {auth.hasPermission("policies.write") && (
          <form
            onSubmit={(e) => {
              e.preventDefault();
              publishMut.mutate();
            }}
            className="lg:col-span-5 h-fit rounded-[12px] border border-[var(--app-border)] bg-[var(--app-card)] p-5 space-y-4"
          >
            <h2 className="text-[15px] font-medium">Publish new policy version</h2>
            <div>
              <label className="mb-1 block text-[12px] text-[var(--app-muted)]">Title</label>
              <input
                required
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                placeholder="Eid Return Extension Notice"
                className="focus-ring h-9 w-full rounded-[8px] border border-[var(--app-border)] bg-[var(--app-bg)] px-3 text-[13px]"
              />
            </div>
            <div>
              <label className="mb-1 block text-[12px] text-[var(--app-muted)]">Effective date (UTC)</label>
              <input
                type="datetime-local"
                required
                value={effectiveFrom}
                onChange={(e) => setEffectiveFrom(e.target.value)}
                className="focus-ring h-9 w-full rounded-[8px] border border-[var(--app-border)] bg-[var(--app-bg)] px-3 font-mono text-[13px]"
              />
            </div>
            <div>
              <label className="mb-1 block text-[12px] text-[var(--app-muted)]">Policy markdown</label>
              <textarea
                required
                rows={7}
                value={contentMd}
                onChange={(e) => setContentMd(e.target.value)}
                placeholder="- Returns: accepted within 14 days during Eid..."
                className="focus-ring w-full rounded-[8px] border border-[var(--app-border)] bg-[var(--app-bg)] p-3 text-[13px]"
              />
            </div>
            <button
              type="submit"
              disabled={publishMut.isPending}
              className="h-9 w-full rounded-[8px] bg-[var(--accent)] text-[13px] font-medium text-[var(--accent-ink)] hover:bg-[var(--accent-hover)] disabled:opacity-60"
            >
              {publishMut.isPending ? "Publishing..." : "Publish version"}
            </button>
          </form>
        )}
      </div>
    </AppShell>
  );
}
