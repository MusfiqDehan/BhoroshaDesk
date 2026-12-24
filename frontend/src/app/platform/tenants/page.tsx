"use client";

import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { AppShell } from "@/components/app-shell";
import { StatusDot } from "@/components/ui/primitives";
import { apiFetch, formatBDT } from "@/lib/api";
import { useAuth } from "@/lib/auth";

export default function PlatformTenantsPage() {
  const auth = useAuth();
  const qc = useQueryClient();
  const [slug, setSlug] = useState("");
  const [name, setName] = useState("");
  const [category, setCategory] = useState("retail");

  const { data } = useQuery({
    queryKey: ["platform-tenants"],
    queryFn: () => apiFetch<{ data: any[] }>("/api/v1/platform/tenants"),
    enabled: !auth.loading && Boolean(auth.user),
  });

  const createMut = useMutation({
    mutationFn: () =>
      apiFetch("/api/v1/platform/tenants", {
        method: "POST",
        body: JSON.stringify({ slug, name, category, plan_code: "group", auto_refund_limit_bdt: 2000 }),
      }),
    onSuccess: (res: any) => {
      toast.success(`Brand ${res.data.slug} created (${res.data.subdomain})`);
      setSlug("");
      setName("");
      qc.invalidateQueries({ queryKey: ["platform-tenants"] });
      qc.invalidateQueries({ queryKey: ["platform-overview"] });
    },
    onError: (err: any) => toast.error(err.message),
  });

  const updateMut = useMutation({
    mutationFn: ({ id, payload }: { id: string; payload: any }) =>
      apiFetch(`/api/v1/platform/tenants/${id}`, {
        method: "PATCH",
        body: JSON.stringify(payload),
      }),
    onSuccess: (res: any) => {
      toast.success(
        res.data.new_webhook_secret
          ? `Updated. New HMAC secret: ${res.data.new_webhook_secret.slice(0, 12)}...`
          : "Brand settings updated"
      );
      qc.invalidateQueries({ queryKey: ["platform-tenants"] });
      qc.invalidateQueries({ queryKey: ["platform-overview"] });
    },
    onError: (err: any) => toast.error(err.message),
  });

  const tenants = data?.data || [];

  return (
    <AppShell mode="platform" title="Brands & security" subtitle="Subdomains, refund limits & webhook HMAC controls">
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        <div className="lg:col-span-8 space-y-4">
          {tenants.map((t: any) => (
            <div key={t.id} className="rounded-[12px] border border-[var(--app-border)] bg-[var(--app-card)] p-5">
              <div className="flex flex-wrap items-start justify-between gap-4">
                <div>
                  <div className="flex items-center gap-3">
                    <h3 className="text-[16px] font-medium">{t.name}</h3>
                    <StatusDot tone={t.status === "active" ? "positive" : "warning"} label={t.status} />
                  </div>
                  <p className="mt-1 font-mono text-[12px] text-[var(--app-muted)]">
                    slug:{t.slug} · {t.subdomain} · {t.branch_count} branches · plan:{t.plan_code}
                  </p>
                </div>
                <div className="text-right">
                  <p className="text-[12px] text-[var(--app-muted)]">Auto-refund limit</p>
                  <p className="font-mono text-[16px] font-medium tabular-nums">{formatBDT(t.auto_refund_limit_bdt)}</p>
                </div>
              </div>

              <div className="mt-4 flex flex-wrap items-center gap-2 pt-4 border-t border-[var(--app-border)]">
                <button
                  type="button"
                  onClick={() =>
                    updateMut.mutate({
                      id: t.id,
                      payload: { webhook_hmac_required: !t.webhook_hmac_required },
                    })
                  }
                  className="h-8 rounded-[8px] border border-[var(--app-border)] bg-[var(--app-bg)] px-3 text-[12px] hover:bg-[var(--app-raised)]"
                >
                  HMAC: {t.webhook_hmac_required ? "Required (turn off)" : "Open (enforce)"}
                </button>
                <button
                  type="button"
                  onClick={() =>
                    updateMut.mutate({
                      id: t.id,
                      payload: { status: t.status === "active" ? "suspended" : "active" },
                    })
                  }
                  className="h-8 rounded-[8px] border border-[var(--app-border)] bg-[var(--app-bg)] px-3 text-[12px] hover:bg-[var(--app-raised)]"
                >
                  {t.status === "active" ? "Suspend brand" : "Activate brand"}
                </button>
                <button
                  type="button"
                  onClick={() =>
                    updateMut.mutate({
                      id: t.id,
                      payload: { auto_refund_limit_bdt: t.auto_refund_limit_bdt === 2000 ? 1000 : 2000 },
                    })
                  }
                  className="h-8 rounded-[8px] border border-[var(--app-border)] bg-[var(--app-bg)] px-3 text-[12px] hover:bg-[var(--app-raised)]"
                >
                  Toggle limit (1,000 / 2,000)
                </button>
              </div>
            </div>
          ))}
        </div>

        <form
          onSubmit={(e) => {
            e.preventDefault();
            createMut.mutate();
          }}
          className="lg:col-span-4 h-fit rounded-[12px] border border-[var(--app-border)] bg-[var(--app-card)] p-5 space-y-4"
        >
          <h2 className="text-[15px] font-medium">Provision new brand</h2>
          <input
            required
            pattern="^[a-z0-9-]+$"
            placeholder="slug (e.g. zenith)"
            value={slug}
            onChange={(e) => setSlug(e.target.value.toLowerCase())}
            className="focus-ring h-9 w-full rounded-[8px] border border-[var(--app-border)] bg-[var(--app-bg)] px-3 font-mono text-[13px]"
          />
          <input
            required
            placeholder="Brand name"
            value={name}
            onChange={(e) => setName(e.target.value)}
            className="focus-ring h-9 w-full rounded-[8px] border border-[var(--app-border)] bg-[var(--app-bg)] px-3 text-[13px]"
          />
          <select
            value={category}
            onChange={(e) => setCategory(e.target.value)}
            className="focus-ring h-9 w-full rounded-[8px] border border-[var(--app-border)] bg-[var(--app-bg)] px-3 text-[13px]"
          >
            <option value="fashion">Fashion</option>
            <option value="electronics">Electronics</option>
            <option value="grocery">Grocery</option>
            <option value="retail">General retail</option>
          </select>
          <button
            type="submit"
            disabled={createMut.isPending}
            className="h-9 w-full rounded-[8px] bg-[var(--accent)] text-[13px] font-medium text-[var(--accent-ink)] hover:bg-[var(--accent-hover)]"
          >
            Create brand tenant
          </button>
        </form>
      </div>
    </AppShell>
  );
}
