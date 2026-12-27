"use client";

import React, { useState } from "react";
import dynamic from "next/dynamic";
import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { AppShell } from "@/components/app-shell";
import { SkeletonBlock, StatCard, StatCardsSkeleton, StatusDot } from "@/components/ui/primitives";
import { apiFetch, formatBDT, formatUSD } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { formatAlertMessage } from "@/lib/labels";

const TelemetryChart = dynamic(
  () => import("@/components/telemetry-chart").then((m) => m.TelemetryChart),
  {
    ssr: false,
    loading: () => <SkeletonBlock className="h-[260px] sm:h-[320px] w-full" />,
  }
);

export default function TenantDashboardPage() {
  const auth = useAuth();
  const qc = useQueryClient();
  const [chartMetric, setChartMetric] = useState<"latency_ms" | "cost_usd_milli">("latency_ms");

  const ackMut = useMutation({
    mutationFn: (id: string) =>
      apiFetch(`/api/v1/tenants/current/alerts/${id}/acknowledge`, { method: "POST" }),
    onSuccess: () => {
      toast.success("Alert acknowledged");
      void qc.invalidateQueries({ queryKey: ["tenant-dashboard"] });
    },
    onError: (err: any) => toast.error(err.message),
  });

  const { data, isLoading, error } = useQuery({
    queryKey: ["tenant-dashboard", auth.activeTenantSlug],
    queryFn: () => apiFetch<{ data: any }>("/api/v1/tenants/current/dashboard"),
    enabled: !auth.loading && Boolean(auth.user),
    refetchInterval: 20_000,
    refetchIntervalInBackground: false,
  });

  const d = data?.data;
  const k = d?.kpis;

  return (
    <AppShell
      mode="tenant"
      title={d?.tenant?.name || "Brand desk"}
      subtitle={d?.tenant?.subdomain}
    >
      {isLoading ? (
        <div className="space-y-6">
          <StatCardsSkeleton count={4} />
          <SkeletonBlock className="h-[340px] w-full rounded-[12px]" />
        </div>
      ) : error ? (
        <p className="text-[14px] text-[var(--negative)]">{(error as Error).message}</p>
      ) : (
        <div className="space-y-6">
          {/* 4 compact KPI cards covering cost, latency, failures, pending approvals */}
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
            <StatCard
              label="Messages processed"
              value={String(k?.total_messages ?? 0)}
              meta={`Auto limit ${formatBDT(d?.tenant?.auto_refund_limit_bdt ?? 2000)}`}
            />
            <StatCard
              label="Avg cost per message"
              value={formatUSD(k?.avg_cost_usd ?? 0)}
              meta={`Budget < $${(k?.cost_budget_usd ?? 0.005).toFixed(3)}`}
              accent={(k?.avg_cost_usd ?? 0) < (k?.cost_budget_usd ?? 0.005)}
            />
            <StatCard
              label="p95 latency"
              value={`${k?.p95_latency_ms ?? 0} ms`}
              meta={`${k?.total_failures ?? 0} failures (${k?.failed_refunds ?? 0} refund · ${k?.failed_events ?? 0} msg)`}
            />
            <StatCard
              label="Pending approvals"
              value={String(k?.pending_approvals ?? 0)}
              meta={`${k?.completed_refunds ?? 0} refunded · ${k?.open_alerts ?? 0} open alerts`}
            />
          </div>

          {/* Primary chart (2/3) + approvals & alerts stack (1/3) */}
          <div className="grid grid-cols-1 gap-6 xl:grid-cols-12 items-stretch">
            <div className="flex flex-col xl:col-span-8 rounded-[12px] border border-[var(--app-border)] bg-[var(--app-card)] p-4 sm:p-5">
              <div className="mb-4 flex flex-wrap items-start justify-between gap-3">
                <div>
                  <h2 className="text-[15px] font-medium text-[var(--app-ink)]">
                    {chartMetric === "latency_ms" ? "Decision latency by event" : "Message cost by event"}
                  </h2>
                  <p className="text-[12px] text-[var(--app-muted)]">
                    Recent 24 webhook executions ({chartMetric === "latency_ms" ? "milliseconds" : "milli-USD"})
                  </p>
                </div>
                <div className="flex items-center gap-2">
                  <div className="inline-flex rounded-[7px] border border-[var(--app-border)] bg-[var(--app-bg)] p-0.5">
                    <button
                      type="button"
                      onClick={() => setChartMetric("latency_ms")}
                      className={`rounded-[5px] px-2.5 py-1 font-mono text-[11.5px] font-medium transition-colors ${
                        chartMetric === "latency_ms"
                          ? "bg-[var(--app-card)] text-[var(--app-ink)] shadow-xs"
                          : "text-[var(--app-muted)] hover:text-[var(--app-ink)]"
                      }`}
                    >
                      Latency
                    </button>
                    <button
                      type="button"
                      onClick={() => setChartMetric("cost_usd_milli")}
                      className={`rounded-[5px] px-2.5 py-1 font-mono text-[11.5px] font-medium transition-colors ${
                        chartMetric === "cost_usd_milli"
                          ? "bg-[var(--app-card)] text-[var(--app-ink)] shadow-xs"
                          : "text-[var(--app-muted)] hover:text-[var(--app-ink)]"
                      }`}
                    >
                      Cost
                    </button>
                  </div>
                  <span className="hidden sm:inline font-mono text-[12px] font-medium text-[var(--app-secondary)]">
                    {chartMetric === "latency_ms" ? "Target < 2,500 ms" : "Budget < 5 m$"}
                  </span>
                </div>
              </div>
              <TelemetryChart series={d?.series || []} metric={chartMetric} />
            </div>

            <div className="flex flex-col gap-6 xl:col-span-4">
              <div className="rounded-[12px] border border-[var(--app-border)] bg-[var(--app-card)] p-4 sm:p-5">
                <div className="mb-3 flex items-center justify-between gap-2">
                  <h2 className="text-[15px] font-medium">Pending approvals</h2>
                  <Link href="/app/approvals" className="text-[12px] text-[var(--accent-text)] hover:underline">
                    View all
                  </Link>
                </div>
                {d?.pending_list?.length ? (
                  <div className="divide-y divide-[var(--app-border)]">
                    {d.pending_list.map((r: any) => (
                      <div key={r.id} className="flex items-center justify-between gap-3 py-2.5 first:pt-1 last:pb-0">
                        <div className="min-w-0">
                          <p className="truncate font-mono text-[13px] text-[var(--app-ink)]">{r.order_id}</p>
                          <p className="truncate font-mono text-[12px] text-[var(--app-secondary)]">
                            {r.policy_version_tag}
                          </p>
                        </div>
                        <span className="shrink-0 font-mono text-[13px] font-medium tabular-nums">
                          {formatBDT(r.amount_bdt)}
                        </span>
                      </div>
                    ))}
                  </div>
                ) : (
                  <p className="text-[13px] text-[var(--app-muted)]">No refunds awaiting approval.</p>
                )}
              </div>

              <div className="flex-1 rounded-[12px] border border-[var(--app-border)] bg-[var(--app-card)] p-4 sm:p-5">
                <h2 className="text-[15px] font-medium mb-3">Active alerts</h2>
                {d?.alerts?.length ? (
                  <div className="space-y-3">
                    {d.alerts.slice(0, 6).map((a: any) => (
                      <div key={a.id} className="border-b border-[var(--app-border)] pb-2.5 last:border-0 last:pb-0">
                        <div className="flex items-start justify-between gap-2">
                          <StatusDot
                            tone={
                              a.severity === "critical"
                                ? "negative"
                                : a.severity === "warning"
                                ? "warning"
                                : "neutral"
                            }
                            label={a.title}
                          />
                          {!a.acknowledged ? (
                            <button
                              type="button"
                              disabled={ackMut.isPending}
                              onClick={() => ackMut.mutate(a.id)}
                              className="shrink-0 rounded-[5px] border border-[var(--app-border)] bg-[var(--app-bg)] px-2.5 py-0.5 text-[11.5px] font-medium text-[var(--app-secondary)] hover:bg-[var(--app-raised)] hover:text-[var(--app-ink)]"
                            >
                              Acknowledge
                            </button>
                          ) : (
                            <span className="text-[11.5px] text-[var(--app-muted)]">Acknowledged</span>
                          )}
                        </div>
                        <p className="mt-1 pl-4 text-[12.5px] text-[var(--app-secondary)]">
                          {formatAlertMessage(a.message)}
                        </p>
                      </div>
                    ))}
                  </div>
                ) : (
                  <p className="text-[13px] text-[var(--app-muted)]">All latency, cost, and safety checks nominal.</p>
                )}
              </div>
            </div>
          </div>
        </div>
      )}
    </AppShell>
  );
}
