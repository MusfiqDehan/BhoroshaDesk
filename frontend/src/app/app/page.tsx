"use client";

import React from "react";
import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useTheme } from "next-themes";
import { toast } from "sonner";
import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { AppShell } from "@/components/app-shell";
import { StatCard, StatusDot } from "@/components/ui/primitives";
import { apiFetch, formatBDT, formatUSD } from "@/lib/api";
import { useAuth } from "@/lib/auth";

export default function TenantDashboardPage() {
  const auth = useAuth();
  const qc = useQueryClient();
  const { resolvedTheme } = useTheme();
  const isDark = resolvedTheme === "dark";
  const chartStroke = isDark ? "#4ade80" : "#14532d";
  const chartTick = isDark ? "#d1d6df" : "#373c44";
  const chartGrid = isDark ? "rgba(245,246,248,0.14)" : "rgba(15,17,21,0.12)";

  const ackMut = useMutation({
    mutationFn: (id: string) =>
      apiFetch(`/api/v1/tenants/current/alerts/${id}/acknowledge`, { method: "POST" }),
    onSuccess: () => {
      toast.success("Alert acknowledged");
      qc.invalidateQueries({ queryKey: ["tenant-dashboard"] });
    },
    onError: (err: any) => toast.error(err.message),
  });
  const { data, isLoading, error } = useQuery({
    queryKey: ["tenant-dashboard", auth.activeTenantSlug],
    queryFn: () => apiFetch<{ data: any }>("/api/v1/tenants/current/dashboard"),
    enabled: !auth.loading && Boolean(auth.user),
    refetchInterval: 15_000,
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
        <p className="text-[14px] text-[var(--app-muted)]">Loading metrics...</p>
      ) : error ? (
        <p className="text-[14px] text-[var(--negative)]">{(error as Error).message}</p>
      ) : (
        <div className="space-y-6">
          {/* 4 compact numbers-only stat cards */}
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
              meta="Webhook + safety pipeline"
            />
            <StatCard
              label="Pending approvals"
              value={String(k?.pending_approvals ?? 0)}
              meta={`${k?.completed_refunds ?? 0} refunded · ${k?.failed_refunds ?? 0} failed`}
            />
          </div>

          {/* Primary chart (2/3) + narrow approvals & alerts list (1/3) */}
          <div className="grid grid-cols-1 gap-6 xl:grid-cols-12 items-stretch">
            <div className="flex flex-col xl:col-span-8 rounded-[12px] border border-[var(--app-border)] bg-[var(--app-card)] p-5">
              <div className="mb-4 flex flex-wrap items-start justify-between gap-2">
                <div>
                  <h2 className="text-[15px] font-medium text-[var(--app-ink)]">
                    Decision latency by event
                  </h2>
                  <p className="text-[12px] text-[var(--app-muted)]">
                    Recent 24 webhook executions (milliseconds)
                  </p>
                </div>
                <span className="font-mono text-[12px] font-medium text-[var(--app-secondary)]">
                  Target &lt; 2,500 ms
                </span>
              </div>
              <div className="min-h-[320px] flex-1 w-full">
                {d?.series?.length > 0 ? (
                  <ResponsiveContainer width="100%" height="100%">
                    <AreaChart data={d.series} margin={{ top: 8, right: 24, left: 0, bottom: 0 }}>
                      <CartesianGrid strokeDasharray="3 3" stroke={chartGrid} vertical={false} />
                      <XAxis
                        dataKey="label"
                        tick={{ fontSize: 12, fill: chartTick }}
                        tickLine={false}
                        axisLine={false}
                      />
                      <YAxis
                        tick={{ fontSize: 12, fill: chartTick }}
                        tickLine={false}
                        axisLine={false}
                        width={46}
                      />
                      <Tooltip
                        contentStyle={{
                          background: "var(--app-card)",
                          border: "1px solid var(--app-border)",
                          color: "var(--app-ink)",
                          borderRadius: "8px",
                          fontSize: "13px",
                        }}
                      />
                      <Area
                        type="monotone"
                        dataKey="latency_ms"
                        stroke={chartStroke}
                        strokeWidth={2}
                        fill={chartStroke}
                        fillOpacity={isDark ? 0.16 : 0.12}
                      />
                    </AreaChart>
                  </ResponsiveContainer>
                ) : (
                  <div className="flex h-full items-center justify-center text-[13px] text-[var(--app-muted)]">
                    No webhook traffic yet. Send a message from the Simulator to populate live telemetry.
                  </div>
                )}
              </div>
            </div>

            <div className="flex flex-col gap-6 xl:col-span-4">
              <div className="rounded-[12px] border border-[var(--app-border)] bg-[var(--app-card)] p-5">
                <div className="mb-3 flex items-center justify-between gap-2">
                  <h2 className="text-[15px] font-medium">Pending approvals</h2>
                  <Link href="/app/approvals" className="text-[12px] text-[var(--accent)] hover:underline">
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

              <div className="flex-1 rounded-[12px] border border-[var(--app-border)] bg-[var(--app-card)] p-5">
                <h2 className="text-[15px] font-medium mb-3">Active alerts</h2>
                {d?.alerts?.length ? (
                  <div className="space-y-3">
                    {d.alerts.slice(0, 5).map((a: any) => (
                      <div key={a.id} className="border-b border-[var(--app-border)] pb-2.5 last:border-0 last:pb-0">
                        <div className="flex items-start justify-between gap-2">
                          <StatusDot
                            tone={a.severity === "critical" ? "negative" : a.severity === "warning" ? "warning" : "neutral"}
                            label={a.title}
                          />
                          {!a.acknowledged ? (
                            <button
                              type="button"
                              disabled={ackMut.isPending}
                              onClick={() => ackMut.mutate(a.id)}
                              className="shrink-0 rounded-[5px] border border-[var(--app-border)] bg-[var(--app-bg)] px-2 py-0.5 font-mono text-[11px] font-medium text-[var(--app-secondary)] hover:bg-[var(--app-raised)] hover:text-[var(--app-ink)]"
                            >
                              Ack
                            </button>
                          ) : (
                            <span className="font-mono text-[11px] text-[var(--app-muted)]">Acked</span>
                          )}
                        </div>
                        <p className="mt-1 pl-4 text-[12.5px] text-[var(--app-secondary)]">{a.message}</p>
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
