"use client";

import React, { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { AppShell } from "@/components/app-shell";
import { StatusDot } from "@/components/ui/primitives";
import { apiFetch, formatBDT } from "@/lib/api";
import { useAuth } from "@/lib/auth";

export default function OrdersPage() {
  const auth = useAuth();
  const [tab, setTab] = useState<"all" | "needs_review" | "unknown">("all");
  const [search, setSearch] = useState("");

  const { data, isLoading } = useQuery({
    queryKey: ["tenant-orders", auth.activeTenantSlug, tab, search],
    queryFn: () => {
      const params = new URLSearchParams();
      if (tab === "needs_review") params.set("quality", "needs_review");
      if (tab === "unknown") params.set("status", "unknown");
      if (search.trim()) params.set("q", search.trim());
      return apiFetch<{ data: any }>(`/api/v1/tenants/current/orders?${params.toString()}`);
    },
    enabled: !auth.loading && Boolean(auth.user),
  });

  const orders = data?.data?.orders || [];
  const summary = data?.data?.ingestion_summary;

  return (
    <AppShell mode="tenant" title="Orders & data quality" subtitle="Cleaned from orders.csv with quarantine tracking">
      {summary && (
        <div className="mb-5 grid grid-cols-2 gap-3 sm:grid-cols-5">
          {[
            ["Raw rows", summary.total_raw_rows],
            ["Loaded unique", summary.unique_orders_loaded],
            ["Deduped", summary.duplicates_removed],
            ["Quarantined", summary.loaded_needs_review],
            ["Unknown status", summary.loaded_unknown_status],
          ].map(([label, val]) => (
            <div key={String(label)} className="rounded-[10px] border border-[var(--app-border)] bg-[var(--app-card)] p-3.5">
              <p className="text-[12px] text-[var(--app-muted)]">{label}</p>
              <p className="mt-1 font-mono text-[20px] font-medium tabular-nums">{val}</p>
            </div>
          ))}
        </div>
      )}

      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <div className="flex gap-2">
          {[
            ["all", "All orders"],
            ["needs_review", "Needs review"],
            ["unknown", "Unknown status"],
          ].map(([k, lbl]) => (
            <button
              key={k}
              type="button"
              onClick={() => setTab(k as any)}
              className={`h-8 rounded-[8px] border px-3 text-[13px] ${
                tab === k
                  ? "border-[var(--app-border)] bg-[var(--app-card)] font-medium text-[var(--app-ink)]"
                  : "border-transparent text-[var(--app-secondary)] hover:bg-[var(--app-raised)]"
              }`}
            >
              {lbl}
            </button>
          ))}
        </div>
        <input
          type="text"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          placeholder="Search order ID, phone, item"
          className="focus-ring h-9 w-full sm:w-64 rounded-[8px] border border-[var(--app-border)] bg-[var(--app-card)] px-3 text-[13px]"
        />
      </div>

      <div className="overflow-x-auto rounded-[12px] border border-[var(--app-border)] bg-[var(--app-card)]">
        <table className="w-full text-left text-[13px]">
          <thead className="border-b border-[var(--app-border)] text-[var(--app-muted)]">
            <tr>
              <th className="px-4 py-3 font-medium">Order ID</th>
              <th className="px-4 py-3 font-medium">Phone (E.164)</th>
              <th className="px-4 py-3 font-medium">Item</th>
              <th className="px-4 py-3 font-medium text-right">Total</th>
              <th className="px-4 py-3 font-medium">Date</th>
              <th className="px-4 py-3 font-medium">Status</th>
              <th className="px-4 py-3 font-medium">Quality</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-[var(--app-border)]">
            {isLoading ? (
              <tr>
                <td colSpan={7} className="px-4 py-6 text-center text-[var(--app-muted)]">Loading...</td>
              </tr>
            ) : orders.map((o: any) => (
              <tr key={o.id} className="hover:bg-[var(--app-raised)]/50">
                <td className="px-4 py-3 font-mono">{o.order_id}</td>
                <td className="px-4 py-3 font-mono text-[var(--app-secondary)]">{o.phone_e164}</td>
                <td className="px-4 py-3">{o.item} × {o.qty}</td>
                <td className={`px-4 py-3 text-right font-mono tabular-nums ${o.total_bdt <= 0 ? "text-[var(--negative)]" : ""}`}>
                  {formatBDT(o.total_bdt)}
                </td>
                <td className="px-4 py-3 font-mono text-[var(--app-secondary)]">
                  {o.order_date || `invalid (${o.order_date_raw})`}
                </td>
                <td className="px-4 py-3">
                  <StatusDot
                    tone={o.status === "delivered" ? "positive" : o.status === "unknown" ? "warning" : "neutral"}
                    label={o.status}
                  />
                </td>
                <td className="px-4 py-3">
                  <StatusDot
                    tone={o.data_quality_status === "needs_review" ? "negative" : "positive"}
                    label={o.data_quality_status.replace(/_/g, " ")}
                  />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </AppShell>
  );
}
