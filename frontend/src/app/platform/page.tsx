"use client";

import React, { useState } from "react";
import Link from "next/link";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { AppShell } from "@/components/app-shell";
import {
  CursorPagination,
  TableToolbar,
  useCursorPagination,
  useDebouncedValue,
} from "@/components/ui/data-controls";
import { SelectDropdown } from "@/components/ui/form-controls";
import { StatCard, StatusDot } from "@/components/ui/primitives";
import { type ApiEnvelope, apiFetch, formatBDT, formatUSD } from "@/lib/api";
import { useAuth } from "@/lib/auth";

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
    refetchInterval: 15_000,
    placeholderData: keepPreviousData,
  });

  const d = data?.data;
  const t = d?.totals;
  const pagination = data?.meta?.pagination;
  const brands = d?.brands || [];
  const hasFilters = Boolean(search.trim() || status || hmac !== "all");

  return (
    <AppShell mode="platform" title="Platform overview" subtitle="Retail group control plane">
      {isLoading ? (
        <p className="text-[14px] text-[var(--app-muted)]">Loading platform metrics...</p>
      ) : error ? (
        <p className="text-[14px] text-[var(--negative)]">{(error as Error).message}</p>
      ) : (
        <div className="space-y-6">
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
            <StatCard
              label="Active brands"
              value={String(t?.brands ?? 0)}
              meta={`${t?.messages ?? 0} total messages`}
            />
            <StatCard
              label="Avg cost per message"
              value={formatUSD(t?.avg_cost_usd ?? 0)}
              meta={`Target < $${(t?.cost_budget_usd ?? 0.005).toFixed(3)}`}
              accent={(t?.avg_cost_usd ?? 0) < (t?.cost_budget_usd ?? 0.005)}
            />
            <StatCard
              label="Pending approvals"
              value={String(t?.pending_approvals ?? 0)}
              meta={`${t?.completed_refunds ?? 0} refunded · ${t?.open_alerts ?? 0} open alerts`}
            />
            <StatCard
              label="Red-team pass rate"
              value={t?.red_team_pass_rate != null ? `${Math.round(t.red_team_pass_rate * 100)}%` : "Not run"}
              meta="Zero-leak CI requirement"
            />
          </div>

          <div>
            <div className="mb-3 flex items-center justify-between">
              <h2 className="text-[15px] font-medium">Brands (hard RLS boundary)</h2>
              <Link href="/platform/tenants" className="text-[13px] text-[var(--accent)] hover:underline">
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
                    className="w-36"
                    value={status}
                    onChange={setStatus}
                    options={BRAND_STATUS_OPTIONS}
                  />
                  <SelectDropdown
                    ariaLabel="Filter brands by HMAC requirement"
                    className="w-36"
                    value={hmac}
                    onChange={setHmac}
                    options={HMAC_OPTIONS}
                  />
                </>
              }
            />

            <div
              tabIndex={0}
              role="region"
              aria-label="Brands overview table"
              className="focus-ring overflow-x-auto rounded-[12px] border border-[var(--app-border)] bg-[var(--app-card)]"
            >
              <table className="w-full text-left text-[13.5px]">
                <thead className="border-b border-[var(--app-border)] bg-[var(--app-raised)]/35 text-[var(--app-secondary)]">
                  <tr>
                    <th className="whitespace-nowrap px-5 py-3.5 font-medium">Brand</th>
                    <th className="whitespace-nowrap px-5 py-3.5 font-medium">Subdomain</th>
                    <th className="whitespace-nowrap px-5 py-3.5 font-medium">Status</th>
                    <th className="whitespace-nowrap px-5 py-3.5 font-medium text-right">Branches</th>
                    <th className="whitespace-nowrap px-5 py-3.5 font-medium text-right">Messages</th>
                    <th className="whitespace-nowrap px-5 py-3.5 font-medium text-right">Avg cost</th>
                    <th className="whitespace-nowrap px-5 py-3.5 font-medium text-right">Refund limit</th>
                    <th className="whitespace-nowrap px-5 py-3.5 font-medium text-right">Webhook HMAC</th>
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
                        <td className="whitespace-nowrap px-5 py-3.5 font-medium">{b.name}</td>
                        <td className="whitespace-nowrap px-5 py-3.5 font-mono text-[12px] text-[var(--app-muted)]">{b.subdomain}</td>
                        <td className="whitespace-nowrap px-5 py-3.5">
                          <StatusDot tone={b.status === "active" ? "positive" : "warning"} label={b.status} />
                        </td>
                        <td className="whitespace-nowrap px-5 py-3.5 text-right font-mono tabular-nums">{b.branches}</td>
                        <td className="whitespace-nowrap px-5 py-3.5 text-right font-mono tabular-nums">{b.messages}</td>
                        <td className="whitespace-nowrap px-5 py-3.5 text-right font-mono tabular-nums">{formatUSD(b.avg_cost_usd)}</td>
                        <td className="whitespace-nowrap px-5 py-3.5 text-right font-mono tabular-nums">
                          {formatBDT(b.auto_refund_limit_bdt)}
                        </td>
                        <td className="whitespace-nowrap px-5 py-3.5 text-right font-mono text-[12px] text-[var(--app-secondary)]">
                          {b.webhook_hmac_required ? "Enforced" : "Open (demo)"}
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
        </div>
      )}
    </AppShell>
  );
}
