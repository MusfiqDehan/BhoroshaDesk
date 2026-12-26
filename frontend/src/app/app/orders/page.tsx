"use client";

import React, { useState } from "react";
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
import { StatusDot } from "@/components/ui/primitives";
import { type ApiEnvelope, apiFetch, formatBDT } from "@/lib/api";
import { useAuth } from "@/lib/auth";

const QUALITY_OPTIONS = [
  { value: "", label: "All quality" },
  { value: "clean", label: "Clean" },
  { value: "needs_review", label: "Needs review" },
  { value: "resolved", label: "Resolved" },
];

const STATUS_OPTIONS = [
  { value: "", label: "All status" },
  { value: "placed", label: "Placed" },
  { value: "packed", label: "Packed" },
  { value: "shipped", label: "Shipped" },
  { value: "delivered", label: "Delivered" },
  { value: "cancelled", label: "Cancelled" },
  { value: "refunded", label: "Refunded" },
  { value: "unknown", label: "Unknown" },
];

const RESOLVE_STATUS_OPTIONS = [
  { value: "placed", label: "placed" },
  { value: "packed", label: "packed" },
  { value: "shipped", label: "shipped" },
  { value: "delivered", label: "delivered" },
  { value: "cancelled", label: "cancelled" },
  { value: "refunded", label: "refunded" },
];

export default function OrdersPage() {
  const auth = useAuth();
  const qc = useQueryClient();
  const [quality, setQuality] = useState("");
  const [status, setStatus] = useState("");
  const [search, setSearch] = useState("");
  const debouncedSearch = useDebouncedValue(search, 250);
  const pager = useCursorPagination(JSON.stringify([auth.activeTenantSlug, quality, status, debouncedSearch]), 10);

  const [editing, setEditing] = useState<any | null>(null);
  const [newStatus, setNewStatus] = useState("placed");
  const [newTotal, setNewTotal] = useState("");
  const [note, setNote] = useState("Verified against courier & finance sheet");

  const { data, isLoading, isFetching } = useQuery({
    queryKey: [
      "tenant-orders",
      auth.activeTenantSlug,
      quality,
      status,
      debouncedSearch,
      pager.cursor,
      pager.direction,
    ],
    queryFn: () => {
      const params = pager.applyToParams(new URLSearchParams());
      if (quality) params.set("quality", quality);
      if (status) params.set("status", status);
      if (debouncedSearch.trim()) params.set("q", debouncedSearch.trim());
      return apiFetch<ApiEnvelope<any>>(`/api/v1/tenants/current/orders?${params.toString()}`);
    },
    enabled: !auth.loading && Boolean(auth.user),
    placeholderData: keepPreviousData,
  });

  const resolveMut = useMutation({
    mutationFn: () => {
      const body: any = { status: newStatus, note };
      const parsedTotal = Number(newTotal);
      if (newTotal && Number.isFinite(parsedTotal) && parsedTotal > 0) body.total_bdt = Math.round(parsedTotal);
      return apiFetch(`/api/v1/tenants/current/orders/${editing.id}/resolve`, {
        method: "PATCH",
        body: JSON.stringify(body),
      });
    },
    onSuccess: (res: any) => {
      toast.success(`Resolved ${res.data.order_id} and logged audit entry`);
      setEditing(null);
      qc.invalidateQueries({ queryKey: ["tenant-orders"] });
    },
    onError: (err: any) => toast.error(err.message),
  });

  const orders = data?.data?.orders || [];
  const summary = data?.data?.ingestion_summary;
  const pagination = data?.meta?.pagination;
  const hasFilters = Boolean(search.trim() || quality || status);

  return (
    <AppShell mode="tenant" title="Orders & data quality" subtitle="Cleaned from orders.csv with quarantine tracking">
      {summary && (
        <div className="mb-5 grid grid-cols-2 gap-3.5 sm:grid-cols-3 lg:grid-cols-5">
          {[
            ["Raw rows", summary.total_raw_rows],
            ["Loaded unique", summary.unique_orders_loaded],
            ["Deduped", summary.duplicates_removed],
            ["Quarantined", summary.loaded_needs_review],
            ["Unknown status", summary.loaded_unknown_status],
          ].map(([label, val]) => (
            <div key={String(label)} className="rounded-[10px] border border-[var(--app-border)] bg-[var(--app-card)] px-4 py-3.5">
              <p className="text-[12.5px] text-[var(--app-secondary)]">{label}</p>
              <p className="mt-1 font-mono text-[22px] font-semibold tabular-nums">{val}</p>
            </div>
          ))}
        </div>
      )}

      <TableToolbar
        searchValue={search}
        onSearchChange={setSearch}
        searchPlaceholder="Search order ID, phone, item, address"
        hasActiveFilters={hasFilters}
        onReset={() => {
          setSearch("");
          setQuality("");
          setStatus("");
        }}
        filters={
          <>
            <SelectDropdown
              ariaLabel="Filter by data quality"
              className="w-40"
              value={quality}
              onChange={setQuality}
              options={QUALITY_OPTIONS}
            />
            <SelectDropdown
              ariaLabel="Filter by order status"
              className="w-36"
              value={status}
              onChange={setStatus}
              options={STATUS_OPTIONS}
            />
          </>
        }
      />

      <div
        tabIndex={0}
        role="region"
        aria-label="Orders table"
        className="focus-ring overflow-x-auto rounded-[12px] border border-[var(--app-border)] bg-[var(--app-card)]"
      >
        <table className="w-full text-left text-[13.5px]">
          <thead className="border-b border-[var(--app-border)] bg-[var(--app-raised)]/35 text-[var(--app-secondary)]">
            <tr>
              <th className="whitespace-nowrap px-5 py-3.5 font-medium">Order ID</th>
              <th className="whitespace-nowrap px-5 py-3.5 font-medium">Phone (E.164)</th>
              <th className="px-5 py-3.5 font-medium">Item</th>
              <th className="whitespace-nowrap px-5 py-3.5 font-medium text-right">Total</th>
              <th className="whitespace-nowrap px-5 py-3.5 font-medium">Date</th>
              <th className="whitespace-nowrap px-5 py-3.5 font-medium">Status</th>
              <th className="whitespace-nowrap px-5 py-3.5 font-medium">Quality</th>
              <th className="whitespace-nowrap px-5 py-3.5 font-medium text-right">Action</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-[var(--app-border)]">
            {isLoading ? (
              <tr>
                <td colSpan={8} className="px-5 py-8 text-center text-[var(--app-secondary)]">
                  Loading orders...
                </td>
              </tr>
            ) : orders.length === 0 ? (
              <tr>
                <td colSpan={8} className="px-5 py-8 text-center text-[var(--app-secondary)]">
                  No orders match the current search or filters.
                </td>
              </tr>
            ) : (
              orders.map((o: any) => {
                const needsAction = o.data_quality_status === "needs_review" || o.status === "unknown";
                return (
                  <tr key={o.id} className="hover:bg-[var(--app-raised)]/50">
                    <td className="whitespace-nowrap px-5 py-3.5 font-mono font-medium">{o.order_id}</td>
                    <td className="whitespace-nowrap px-5 py-3.5 font-mono text-[var(--app-secondary)]">{o.phone_e164}</td>
                    <td className="px-5 py-3.5">
                      {o.item} × {o.qty}
                    </td>
                    <td
                      className={`whitespace-nowrap px-5 py-3.5 text-right font-mono tabular-nums ${
                        o.total_bdt <= 0 ? "text-[var(--negative)] font-semibold" : ""
                      }`}
                    >
                      {formatBDT(o.total_bdt)}
                    </td>
                    <td className="whitespace-nowrap px-5 py-3.5 font-mono text-[var(--app-secondary)]">
                      {o.order_date || `invalid (${o.order_date_raw})`}
                    </td>
                    <td className="whitespace-nowrap px-5 py-3.5">
                      <StatusDot
                        tone={o.status === "delivered" ? "positive" : o.status === "unknown" ? "warning" : "neutral"}
                        label={o.status}
                      />
                    </td>
                    <td className="whitespace-nowrap px-5 py-3.5">
                      <StatusDot
                        tone={o.data_quality_status === "needs_review" ? "negative" : "positive"}
                        label={o.data_quality_status.replace(/_/g, " ")}
                      />
                    </td>
                    <td className="whitespace-nowrap px-5 py-3.5 text-right">
                      {needsAction && auth.hasPermission("orders.resolve") ? (
                        <button
                          type="button"
                          onClick={() => {
                            setEditing(o);
                            setNewStatus(o.status === "unknown" ? "placed" : o.status);
                            setNewTotal(o.total_bdt > 0 ? String(o.total_bdt) : String(Math.abs(o.total_bdt)));
                            setNote("Verified with ops & courier");
                          }}
                          className="h-8 rounded-[6px] border border-[var(--app-border)] bg-[var(--app-bg)] px-3 text-[12px] font-medium text-[var(--accent-text)] hover:bg-[var(--app-raised)]"
                        >
                          Resolve
                        </button>
                      ) : (
                        <span className="font-mono text-[12px] text-[var(--app-muted)]">—</span>
                      )}
                    </td>
                  </tr>
                );
              })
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

      {editing && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4">
          <form
            onSubmit={(e) => {
              e.preventDefault();
              resolveMut.mutate();
            }}
            className="w-full max-w-md rounded-[14px] border border-[var(--app-border)] bg-[var(--app-card)] p-6 space-y-4"
          >
            <div>
              <h2 className="text-[17px] font-semibold">Resolve {editing.order_id}</h2>
              <p className="mt-1 font-mono text-[12px] text-[var(--app-secondary)]">
                {(editing.data_quality_notes || []).join(" · ") || "manual review"}
              </p>
            </div>
            <div>
              <label className="mb-1 block text-[13px] font-medium text-[var(--app-secondary)]">Verified status</label>
              <SelectDropdown
                ariaLabel="Verified status"
                value={newStatus}
                onChange={setNewStatus}
                options={RESOLVE_STATUS_OPTIONS}
              />
            </div>
            <div>
              <label className="mb-1 block text-[13px] font-medium text-[var(--app-secondary)]">
                Verified total (BDT)
              </label>
              <input
                type="number"
                min={1}
                value={newTotal}
                onChange={(e) => setNewTotal(e.target.value)}
                className="focus-ring h-9 w-full rounded-[8px] border border-[var(--app-border)] bg-[var(--app-bg)] px-3 font-mono text-[13px]"
              />
            </div>
            <div>
              <label className="mb-1 block text-[13px] font-medium text-[var(--app-secondary)]">Audit note</label>
              <textarea
                required
                rows={2}
                value={note}
                onChange={(e) => setNote(e.target.value)}
                className="focus-ring w-full rounded-[8px] border border-[var(--app-border)] bg-[var(--app-bg)] p-2.5 text-[13px]"
              />
            </div>
            <div className="flex justify-end gap-2 pt-2">
              <button
                type="button"
                onClick={() => setEditing(null)}
                className="h-9 rounded-[8px] border border-[var(--app-border)] px-4 text-[13px] text-[var(--app-secondary)] hover:bg-[var(--app-raised)]"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={resolveMut.isPending}
                className="h-9 rounded-[8px] bg-[var(--accent)] px-4 text-[13px] font-medium text-[var(--accent-ink)] hover:bg-[var(--accent-hover)] disabled:opacity-60"
              >
                {resolveMut.isPending ? "Saving..." : "Save resolution"}
              </button>
            </div>
          </form>
        </div>
      )}
    </AppShell>
  );
}
