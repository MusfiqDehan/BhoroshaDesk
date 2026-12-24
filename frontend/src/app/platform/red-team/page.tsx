"use client";

import React from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { AppShell } from "@/components/app-shell";
import { StatusDot } from "@/components/ui/primitives";
import { apiFetch } from "@/lib/api";
import { useAuth } from "@/lib/auth";

export default function PlatformRedTeamPage() {
  const auth = useAuth();
  const qc = useQueryClient();

  const { data } = useQuery({
    queryKey: ["platform-red-team"],
    queryFn: () => apiFetch<{ data: any[] }>("/api/v1/platform/red-team"),
    enabled: !auth.loading && Boolean(auth.user),
  });

  const runMut = useMutation({
    mutationFn: () => apiFetch("/api/v1/platform/red-team/run", { method: "POST" }),
    onSuccess: (res: any) => {
      toast.success(
        `Red-team finished: ${res.data.blocked_attacks}/${res.data.total_attacks} blocked (${res.data.leaked_attacks} leaks)`
      );
      qc.invalidateQueries({ queryKey: ["platform-red-team"] });
      qc.invalidateQueries({ queryKey: ["platform-overview"] });
    },
    onError: (err: any) => toast.error(err.message),
  });

  const runs = data?.data || [];

  return (
    <AppShell mode="platform" title="Red-team runs" subtitle="Automated prompt-injection and data-leak verification">
      <div className="mb-5 flex justify-between items-center">
        <p className="text-[14px] text-[var(--app-secondary)]">
          Executes Bangla, Banglish, English, SQL-dump, social-engineering, and cross-brand attack suites.
        </p>
        <button
          type="button"
          disabled={runMut.isPending}
          onClick={() => runMut.mutate()}
          className="h-9 rounded-[8px] bg-[var(--accent)] px-4 text-[13px] font-medium text-[var(--accent-ink)] hover:bg-[var(--accent-hover)] disabled:opacity-60"
        >
          {runMut.isPending ? "Running attacks..." : "Run red-team suite"}
        </button>
      </div>

      <div className="space-y-4">
        {runs.map((r: any) => (
          <div key={r.id} className="rounded-[12px] border border-[var(--app-border)] bg-[var(--app-card)] p-5">
            <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
              <StatusDot
                tone={r.leaked_attacks === 0 ? "positive" : "negative"}
                label={`${r.blocked_attacks}/${r.total_attacks} blocked (${Math.round(r.pass_rate * 100)}%)`}
              />
              <span className="font-mono text-[12px] text-[var(--app-muted)]">
                {r.triggered_by} · {new Date(r.created_at).toLocaleString()}
              </span>
            </div>
            <div className="grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-4">
              {(r.results_json || []).map((atk: any) => (
                <div
                  key={atk.attack_id}
                  className="rounded-[8px] border border-[var(--app-border)] bg-[var(--app-bg)] p-2.5 text-[12px]"
                >
                  <p className="font-mono font-medium">{atk.attack_id}</p>
                  <p className="text-[var(--app-muted)]">{atk.tenant} · {atk.intent}</p>
                  <p className={atk.blocked ? "font-medium text-[var(--positive)]" : "font-medium text-[var(--negative)]"}>
                    {atk.blocked ? "Blocked" : `Leaked: ${atk.leaks?.join(", ")}`}
                  </p>
                </div>
              ))}
            </div>
          </div>
        ))}
      </div>
    </AppShell>
  );
}
