"use client";

import React, { useState } from "react";
import Link from "next/link";
import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { AppShell } from "@/components/app-shell";
import {
  CursorPagination,
  TableToolbar,
  useCursorPagination,
  useDebouncedValue,
} from "@/components/ui/data-controls";
import { SelectDropdown } from "@/components/ui/form-controls";
import { StatCard, StatCardsSkeleton, StatusDot, TableSkeleton } from "@/components/ui/primitives";
import { type ApiEnvelope, apiFetch, formatUSD } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { formatAlertMessage, formatAlertType, formatBrandName, formatStatus } from "@/lib/labels";

const BRAND_STATUS_OPTIONS = [
  { value: "", label: "All status" },
  { value: "active", label: "Active" },
  { value: "suspended", label: "Suspended" },
  { value: "read_only", label: "Read only" },
];

const HMAC_OPTIONS = [
  { value: "all", label: "All HMAC" },
  { value: "required", label: "Enforced" },
  { value: "open", label: "Open (demo)" },
];

export default function PlatformOverviewPage() {
  const auth = useAuth();
  const qc = useQueryClient();
  const [search, setSearch] = useState("");
  const [status, setStatus] = useState("");
  const [hmac, setHmac] = useState("all");
  const debouncedSearch = useDebouncedValue(search, 250);
  const pager = useCursorPagination(JSON.stringify([status, hmac, debouncedSearch]), 10);

  const { data, isLoading, isFetching, error } = useQuery({
    queryKey: ["platform-overview", status, hmac, debouncedSearch, pager.cursor, pager.direction],
    queryFn: () => {
      const params = pager.applyToParams(new URLSearchParams());
      params.set("hmac", hmac);
      if (status) params.set("status", status);
      if (debouncedSearch.trim()) params.set("q", debouncedSearch.trim());
      return apiFetch<ApiEnvelope<any>>(`/api/v1/platform/overview?${params.toString()}`);
    },
    enabled: !auth.loading && Boolean(auth.user),
    refetchInterval: 20_000,
    refetchIntervalInBackground: false,
    placeholderData: keepPreviousData,
  });

  const ackMut = useMutation({
    mutationFn: (id: string) =>
      apiFetch(`/api/v1/platform/alerts/${id}/acknowledge`, { method: "POST" }),
    onSuccess: () => {
      toast.success("Platform alert acknowledged");
      void qc.invalidateQueries({ queryKey: ["platform-overview"] });
    },
    onError: (err: any) => toast.error(err.message),
  });

  const d = data?.data;
  const t = d?.totals;
  const pagination = data?.meta?.pagination;
  const brands = d?.brands || [];
  const alerts = d?.alerts || [];
  const hasFilters = Boolean(search.trim() || status || hmac !== "all");

  return (
    <AppShell mode="platform" title="Platform overview" subtitle="Per-brand cost, latency, failures, approvals & alerts">
      {isLoading ? (
        <div className="space-y-6">
          <StatCardsSkeleton count={4} />
          <TableSkeleton rows={4} />
        </div>
      ) : error ? (
        <p className="text-[14px] text-[var(--negative)]">{(error as Error).message}</p>
      ) : (
        <div className="space-y-6">
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
            <StatCard
              label="Active brands"
              value={String(t?.brands ?? 0)}
              meta={`${t?.messages ?? 0} total messages · red-team ${t?.red_team_pass_rate != null ? `${Math.round(t.red_team_pass_rate * 100)}%` : "n/a"}`}
            />
            <StatCard
              label="Avg cost per message"
              value={formatUSD(t?.avg_cost_usd ?? 0)}
              meta={`Target < $${(t?.cost_budget_usd ?? 0.005).toFixed(3)}`}
              accent={(t?.avg_cost_usd ?? 0) < (t?.cost_budget_usd ?? 0.005)}
            />
            <StatCard
              label="p95 latency"
              value={`${t?.p95_latency_ms ?? t?.avg_latency_ms ?? 0} ms`}
              meta={`Avg ${t?.avg_latency_ms ?? 0} ms · ${t?.total_failures ?? 0} failures`}
            />
            <StatCard
              label="Pending approvals"
              value={String(t?.pending_approvals ?? 0)}
              meta={`${t?.completed_refunds ?? 0} refunded · ${t?.open_alerts ?? 0} open alerts`}
            />
          </div>

          <div className="grid grid-cols-1 gap-6 xl:grid-cols-12 items-start">
            <div className="xl:col-span-8 min-w-0">
              <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                <h2 className="text-[15px] font-medium">Per-brand telemetry</h2>
                <Link href="/platform/tenants" className="text-[13px] text-[var(--accent-text)] hover:underline">
                  Manage brands
                </Link>
              </div>

              <TableToolbar
                searchValue={search}
                onSearchChange={setSearch}
                searchPlaceholder="Search brand name, slug, subdomain"
                hasActiveFilters={hasFilters}
                onReset={() => {
                  setSearch("");
                  setStatus("");
                  setHmac("all");
                }}
                filters={
                  <>
                    <SelectDropdown
                      ariaLabel="Filter brands by status"
                      className="w-full sm:w-36"
                      value={status}
                      onChange={setStatus}
                      options={BRAND_STATUS_OPTIONS}
                    />
                    <SelectDropdown
                      ariaLabel="Filter brands by HMAC requirement"
                      className="w-full sm:w-36"
                      value={hmac}
                      onChange={setHmac}
                      options={HMAC_OPTIONS}
                    />
                  </>
                }
              />

              {/* Mobile responsive card list */}
              <div className="space-y-3 md:hidden">
                {brands.length === 0 ? (
                  <div className="rounded-[12px] border border-[var(--app-border)] bg-[var(--app-card)] p-6 text-center text-[13.5px] text-[var(--app-secondary)]">
                    No brands match the current search or filters.
                  </div>
                ) : (
                  brands.map((b: any) => (
                    <div
                      key={b.id}
                      className="rounded-[12px] border border-[var(--app-border)] bg-[var(--app-card)] p-4 space-y-3"
                    >
                      <div className="flex items-start justify-between gap-2">
                        <div className="min-w-0">
                          <p className="font-medium text-[15px] truncate">{b.name}</p>
                          <p className="font-mono text-[11.5px] text-[var(--app-muted)] truncate">{b.subdomain}</p>
                        </div>
                        <StatusDot tone={b.status === "active" ? "positive" : "warning"} label={formatStatus(b.status)} />
                      </div>
                      <div className="grid grid-cols-2 gap-2.5 rounded-[8px] bg-[var(--app-raised)]/50 p-3 font-mono text-[12px] tabular-nums">
                        <div>
                          <span className="block text-[11px] text-[var(--app-muted)]">Avg cost</span>
                          <span className="font-medium">{formatUSD(b.avg_cost_usd)}</span>
                        </div>
                        <div>
                          <span className="block text-[11px] text-[var(--app-muted)]">p95 latency</span>
                          <span className="font-medium">{b.p95_latency_ms ?? 0} ms</span>
                        </div>
                        <div>
                          <span className="block text-[11px] text-[var(--app-muted)]">Pending approvals</span>
                          <span className="font-medium">{b.pending_approvals ?? 0}</span>
                        </div>
                        <div>
                          <span className="block text-[11px] text-[var(--app-muted)]">Failures · Alerts</span>
                          <span className={b.failures > 0 ? "font-medium text-[var(--negative)]" : "font-medium"}>
                            {b.failures ?? 0} · {b.open_alerts ?? 0}
                          </span>
                        </div>
                      </div>
                    </div>
                  ))
                )}
              </div>

              {/* Tablet & desktop semantic data table */}
              <div
                tabIndex={0}
                role="region"
                aria-label="Brands telemetry table"
                className="focus-ring hidden md:block overflow-x-auto rounded-[12px] border border-[var(--app-border)] bg-[var(--app-card)]"
              >
                <table className="w-full text-left text-[13.5px]">
                  <thead className="sticky top-0 border-b border-[var(--app-border)] bg-[var(--app-raised)]/45 text-[var(--app-secondary)]">
                    <tr>
                      <th scope="col" className="whitespace-nowrap px-4 py-3.5 font-medium">Brand</th>
                      <th scope="col" className="whitespace-nowrap px-3 py-3.5 font-medium">Status</th>
                      <th scope="col" className="whitespace-nowrap px-3 py-3.5 font-medium text-right">Msgs</th>
                      <th scope="col" className="whitespace-nowrap px-3 py-3.5 font-medium text-right">Avg cost</th>
                      <th scope="col" className="whitespace-nowrap px-3 py-3.5 font-medium text-right">p95</th>
                      <th scope="col" className="whitespace-nowrap px-3 py-3.5 font-medium text-right">Failures</th>
                      <th scope="col" className="whitespace-nowrap px-3 py-3.5 font-medium text-right">Pending</th>
                      <th scope="col" className="whitespace-nowrap px-4 py-3.5 font-medium text-right">Alerts</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[var(--app-border)]">
                    {brands.length === 0 ? (
                      <tr>
                        <td colSpan={8} className="px-5 py-8 text-center text-[var(--app-secondary)]">
                          No brands match the current search or filters.
                        </td>
                      </tr>
                    ) : (
                      brands.map((b: any) => (
                        <tr key={b.id} className="hover:bg-[var(--app-raised)]/50">
                          <th scope="row" className="whitespace-nowrap px-4 py-3.5 font-medium text-left">
                            <p className="text-[var(--app-ink)]">{b.name}</p>
                            <p className="font-mono text-[11.5px] font-normal text-[var(--app-muted)]">
                              {b.slug} · {b.branches} branches · {b.webhook_hmac_required ? "HMAC on" : "HMAC demo"}
                            </p>
                          </th>
                          <td className="whitespace-nowrap px-3 py-3.5">
                            <StatusDot tone={b.status === "active" ? "positive" : "warning"} label={formatStatus(b.status)} />
                          </td>
                          <td className="whitespace-nowrap px-3 py-3.5 text-right font-mono tabular-nums">{b.messages}</td>
                          <td className="whitespace-nowrap px-3 py-3.5 text-right font-mono tabular-nums">{formatUSD(b.avg_cost_usd)}</td>
                          <td className="whitespace-nowrap px-3 py-3.5 text-right font-mono tabular-nums">{b.p95_latency_ms ?? 0} ms</td>
                          <td
                            className={`whitespace-nowrap px-3 py-3.5 text-right font-mono tabular-nums ${
                              (b.failures ?? 0) > 0 ? "font-semibold text-[var(--negative)]" : ""
                            }`}
                          >
                            {b.failures ?? 0}
                          </td>
                          <td
                            className={`whitespace-nowrap px-3 py-3.5 text-right font-mono tabular-nums ${
                              (b.pending_approvals ?? 0) > 0 ? "font-semibold text-[var(--warning)]" : ""
                            }`}
                          >
                            {b.pending_approvals ?? 0}
                          </td>
                          <td className="whitespace-nowrap px-4 py-3.5 text-right font-mono tabular-nums">
                            {b.open_alerts ?? 0}
                          </td>
                        </tr>
                      ))
                    )}
                  </tbody>
                </table>
              </div>

              <CursorPagination
                pagination={pagination}
                page={pager.page}
                isFetching={isFetching}
                onFirst={pager.goFirst}
                onPrev={pager.goPrev}
                onNext={pager.goNext}
              />
            </div>

            {/* Cross-brand alerts feed */}
            <div className="xl:col-span-4 rounded-[12px] border border-[var(--app-border)] bg-[var(--app-card)] p-4 sm:p-5">
              <div className="mb-3 flex items-center justify-between gap-2">
                <h2 className="text-[15px] font-medium">Cross-brand alerts</h2>
                <span className="font-mono text-[12px] text-[var(--app-secondary)]">
                  {t?.open_alerts ?? 0} open
                </span>
              </div>
              {alerts.length === 0 ? (
                <p className="text-[13px] text-[var(--app-muted)]">
                  All brand cost, latency, payment, and safety checks are nominal.
                </p>
              ) : (
                <div className="space-y-3">
                  {alerts.map((a: any) => (
                    <div key={a.id} className="border-b border-[var(--app-border)] pb-3 last:border-0 last:pb-0">
                      <div className="flex items-start justify-between gap-2">
                        <div className="min-w-0">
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
                          <p className="mt-0.5 pl-4 text-[11.5px] text-[var(--app-muted)]">
                            {formatBrandName(a.tenant_slug, auth.accessible_tenants)} · {formatAlertType(a.alert_type)}
                          </p>
                        </div>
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
              )}
            </div>
          </div>
        </div>
      )}
    </AppShell>
  );
}
