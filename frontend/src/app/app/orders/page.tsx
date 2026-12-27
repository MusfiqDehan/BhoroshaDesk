"use client";

import React, { useEffect, useId, useRef, useState } from "react";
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
import { StatusDot, TableSkeleton } from "@/components/ui/primitives";
import { type ApiEnvelope, apiFetch, formatBDT } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { formatDisposition, formatIssueType, formatQualityNote, formatStatus } from "@/lib/labels";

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
  { value: "placed", label: "Placed" },
  { value: "packed", label: "Packed" },
  { value: "shipped", label: "Shipped" },
  { value: "delivered", label: "Delivered" },
  { value: "cancelled", label: "Cancelled" },
  { value: "refunded", label: "Refunded" },
];

export default function OrdersPage() {
  const auth = useAuth();
  const qc = useQueryClient();
  const [quality, setQuality] = useState("");
  const [status, setStatus] = useState("");
  const [search, setSearch] = useState("");
  const [showIssues, setShowIssues] = useState(false);
  const debouncedSearch = useDebouncedValue(search, 250);
  const pager = useCursorPagination(JSON.stringify([auth.activeTenantSlug, quality, status, debouncedSearch]), 10);

  const [editing, setEditing] = useState<any | null>(null);
  const [newStatus, setNewStatus] = useState("placed");
  const [newTotal, setNewTotal] = useState("");
  const [newDate, setNewDate] = useState("");
  const [note, setNote] = useState("Verified against courier & finance sheet");
  const dialogRef = useRef<HTMLDialogElement>(null);
  const dialogTitleId = useId();

  useEffect(() => {
    const dlg = dialogRef.current;
    if (!dlg) return;
    if (editing && !dlg.open) {
      if (typeof dlg.showModal === "function") dlg.showModal();
      else dlg.setAttribute("open", "");
    } else if (!editing && dlg.open) {
      if (typeof dlg.close === "function") dlg.close();
      else dlg.removeAttribute("open");
    }
  }, [editing]);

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
      if (newDate) body.order_date = newDate;
      return apiFetch(`/api/v1/tenants/current/orders/${editing.id}/resolve`, {
        method: "PATCH",
        body: JSON.stringify(body),
      });
    },
    onSuccess: (res: any) => {
      toast.success(`Resolved ${res.data.order_id} and logged audit entry`);
      setEditing(null);
      void qc.invalidateQueries({ queryKey: ["tenant-orders"] });
    },
    onError: (err: any) => toast.error(err.message),
  });

  const orders = data?.data?.orders || [];
  const summary = data?.data?.ingestion_summary;
  const issues = data?.data?.issues || [];
  const pagination = data?.meta?.pagination;
  const hasFilters = Boolean(search.trim() || quality || status);

  function openResolve(o: any) {
    setEditing(o);
    setNewStatus(o.status === "unknown" ? "placed" : o.status);
    setNewTotal(o.total_bdt > 0 ? String(o.total_bdt) : String(Math.abs(o.total_bdt)));
    setNewDate(o.order_date || "");
    setNote("Verified with ops & courier");
  }

  return (
    <AppShell mode="tenant" title="Orders & data quality" subtitle="Cleaned from orders.csv with quarantine tracking">
      {summary && (
        <div className="mb-5 grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
          {[
            ["Raw rows", summary.total_raw_rows],
            ["Loaded unique", summary.unique_orders_loaded],
            ["Exact deduped", summary.duplicates_removed],
            ["Quarantined", summary.loaded_needs_review],
            ["Near-dups", summary.suspected_near_duplicates ?? 0],
            ["Unknown status", summary.loaded_unknown_status],
          ].map(([label, val]) => (
            <div key={String(label)} className="rounded-[10px] border border-[var(--app-border)] bg-[var(--app-card)] px-4 py-3.5">
              <p className="text-[12px] text-[var(--app-secondary)]">{label}</p>
              <p className="mt-1 font-mono text-[22px] font-semibold tabular-nums">{val}</p>
            </div>
          ))}
        </div>
      )}

      {issues.length > 0 && (
        <div className="mb-4 rounded-[10px] border border-[var(--app-border)] bg-[var(--app-card)] px-4 py-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <p className="text-[13px] font-medium text-[var(--app-ink)]">
              Data-cleaning audit notes for this brand ({issues.length} flagged)
            </p>
            <button
              type="button"
              onClick={() => setShowIssues((v) => !v)}
              aria-expanded={showIssues}
              className="focus-ring rounded-[6px] border border-[var(--app-border)] bg-[var(--app-bg)] px-2.5 py-1 font-mono text-[12px] text-[var(--app-secondary)] hover:bg-[var(--app-raised)]"
            >
              {showIssues ? "Hide report" : "View flagged rows"}
            </button>
          </div>
          {showIssues && (
            <ul className="mt-3 max-h-56 space-y-2 overflow-y-auto border-t border-[var(--app-border)] pt-3 text-[12.5px]">
              {issues.map((iss: any, idx: number) => (
                <li key={`${iss.order_id}-${iss.issue_type}-${idx}`} className="flex flex-wrap items-baseline gap-2">
                  <span className="font-mono font-medium text-[var(--app-ink)]">{iss.order_id}</span>
                  <span className="rounded-[4px] border border-[var(--app-border)] bg-[var(--app-raised)] px-1.5 py-0.5 text-[11px] font-medium text-[var(--app-secondary)]">
                    {formatDisposition(iss.disposition)} · {formatIssueType(iss.issue_type)}
                  </span>
                  <span className="text-[var(--app-secondary)]">{iss.detail}</span>
                </li>
              ))}
            </ul>
          )}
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
              className="w-full sm:w-40"
              value={quality}
              onChange={setQuality}
              options={QUALITY_OPTIONS}
            />
            <SelectDropdown
              ariaLabel="Filter by order status"
              className="w-full sm:w-36"
              value={status}
              onChange={setStatus}
              options={STATUS_OPTIONS}
            />
          </>
        }
      />

      {isLoading ? (
        <TableSkeleton rows={6} />
      ) : (
        <>
          {/* Mobile responsive card list */}
          <div className="space-y-3 md:hidden">
            {orders.length === 0 ? (
              <div className="rounded-[12px] border border-[var(--app-border)] bg-[var(--app-card)] p-6 text-center text-[13.5px] text-[var(--app-secondary)]">
                No orders match the current search or filters.
              </div>
            ) : (
              orders.map((o: any) => {
                const hasNearDup = (o.data_quality_notes || []).some((n: string) =>
                  n.includes("suspected_near_duplicate")
                );
                const needsAction =
                  o.data_quality_status === "needs_review" ||
                  o.status === "unknown" ||
                  (hasNearDup && o.data_quality_status !== "resolved");
                return (
                  <div
                    key={o.id}
                    className="rounded-[12px] border border-[var(--app-border)] bg-[var(--app-card)] p-4 space-y-2.5"
                  >
                    <div className="flex items-start justify-between gap-2">
                      <div>
                        <p className="font-mono text-[14px] font-medium">{o.order_id}</p>
                        <p className="font-mono text-[12px] text-[var(--app-secondary)]">{o.phone_e164}</p>
                      </div>
                      <p
                        className={`font-mono text-[15px] font-medium tabular-nums ${
                          o.total_bdt <= 0 ? "text-[var(--negative)] font-semibold" : ""
                        }`}
                      >
                        {formatBDT(o.total_bdt)}
                      </p>
                    </div>
                    <p className="text-[13.5px] text-[var(--app-ink)]">
                      {o.item} × {o.qty}
                    </p>
                    <div className="flex flex-wrap items-center justify-between gap-2 pt-2 border-t border-[var(--app-border)] text-[12px]">
                      <div className="flex flex-wrap items-center gap-3">
                        <span className="font-mono text-[var(--app-secondary)]">
                          {o.order_date || `Invalid (${o.order_date_raw})`}
                        </span>
                        <StatusDot
                          tone={o.status === "delivered" ? "positive" : o.status === "unknown" ? "warning" : "neutral"}
                          label={formatStatus(o.status)}
                        />
                        <StatusDot
                          tone={o.data_quality_status === "needs_review" ? "negative" : "positive"}
                          label={formatStatus(o.data_quality_status)}
                        />
                      </div>
                      {needsAction && auth.hasPermission("orders.resolve") && (
                        <button
                          type="button"
                          onClick={() => openResolve(o)}
                          className="h-8 rounded-[6px] border border-[var(--app-border)] bg-[var(--app-bg)] px-3 text-[12px] font-medium text-[var(--accent-text)] hover:bg-[var(--app-raised)]"
                        >
                          Resolve
                        </button>
                      )}
                    </div>
                  </div>
                );
              })
            )}
          </div>

          {/* Tablet & desktop semantic data table */}
          <div
            tabIndex={0}
            role="region"
            aria-label="Orders table"
            className="focus-ring hidden md:block overflow-x-auto rounded-[12px] border border-[var(--app-border)] bg-[var(--app-card)]"
          >
            <table className="w-full text-left text-[13.5px]">
              <thead className="sticky top-0 border-b border-[var(--app-border)] bg-[var(--app-raised)]/45 text-[var(--app-secondary)]">
                <tr>
                  <th scope="col" className="whitespace-nowrap px-5 py-3.5 font-medium">Order ID</th>
                  <th scope="col" className="whitespace-nowrap px-4 py-3.5 font-medium">Phone (E.164)</th>
                  <th scope="col" className="px-4 py-3.5 font-medium">Item</th>
                  <th scope="col" className="whitespace-nowrap px-4 py-3.5 font-medium text-right">Total</th>
                  <th scope="col" className="whitespace-nowrap px-4 py-3.5 font-medium">Date</th>
                  <th scope="col" className="whitespace-nowrap px-4 py-3.5 font-medium">Status</th>
                  <th scope="col" className="whitespace-nowrap px-4 py-3.5 font-medium">Quality</th>
                  <th scope="col" className="whitespace-nowrap px-5 py-3.5 font-medium text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--app-border)]">
                {orders.length === 0 ? (
                  <tr>
                    <td colSpan={8} className="px-5 py-8 text-center text-[var(--app-secondary)]">
                      No orders match the current search or filters.
                    </td>
                  </tr>
                ) : (
                  orders.map((o: any) => {
                    const hasNearDup = (o.data_quality_notes || []).some((n: string) =>
                      n.includes("suspected_near_duplicate")
                    );
                    const needsAction =
                      o.data_quality_status === "needs_review" ||
                      o.status === "unknown" ||
                      (hasNearDup && o.data_quality_status !== "resolved");
                    return (
                      <tr key={o.id} className="hover:bg-[var(--app-raised)]/50">
                        <th scope="row" className="whitespace-nowrap px-5 py-3.5 font-mono font-medium text-left">
                          {o.order_id}
                        </th>
                        <td className="whitespace-nowrap px-4 py-3.5 font-mono text-[var(--app-secondary)]">{o.phone_e164}</td>
                        <td className="px-4 py-3.5">
                          <p>{o.item} × {o.qty}</p>
                          {hasNearDup && (
                            <p className="text-[11px] font-medium text-[var(--warning)]">Suspected near-duplicate</p>
                          )}
                        </td>
                        <td
                          className={`whitespace-nowrap px-4 py-3.5 text-right font-mono tabular-nums ${
                            o.total_bdt <= 0 ? "text-[var(--negative)] font-semibold" : ""
                          }`}
                        >
                          {formatBDT(o.total_bdt)}
                        </td>
                        <td className="whitespace-nowrap px-4 py-3.5 font-mono text-[var(--app-secondary)]">
                          {o.order_date || (
                            <span className="text-[var(--negative)]">Invalid ({o.order_date_raw})</span>
                          )}
                        </td>
                        <td className="whitespace-nowrap px-4 py-3.5">
                          <StatusDot
                            tone={o.status === "delivered" ? "positive" : o.status === "unknown" ? "warning" : "neutral"}
                            label={formatStatus(o.status)}
                          />
                        </td>
                        <td className="whitespace-nowrap px-4 py-3.5">
                          <StatusDot
                            tone={o.data_quality_status === "needs_review" ? "negative" : "positive"}
                            label={formatStatus(o.data_quality_status)}
                          />
                        </td>
                        <td className="whitespace-nowrap px-5 py-3.5 text-right">
                          {needsAction && auth.hasPermission("orders.resolve") ? (
                            <button
                              type="button"
                              onClick={() => openResolve(o)}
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
        </>
      )}

      <CursorPagination
        pagination={pagination}
        page={pager.page}
        isFetching={isFetching}
        onFirst={pager.goFirst}
        onPrev={pager.goPrev}
        onNext={pager.goNext}
      />

      {/* Native top-layer modal <dialog> for resolving quarantined / unknown orders */}
      <dialog
        ref={dialogRef}
        aria-labelledby={dialogTitleId}
        onClose={() => setEditing(null)}
        onClick={(e) => {
          if (e.target === dialogRef.current) setEditing(null);
        }}
        className="m-auto w-[min(100%-2rem,28rem)] rounded-[14px] border border-[var(--app-border)] bg-[var(--app-card)] p-0 text-[var(--app-ink)] shadow-xl"
      >
        {editing && (
          <form
            onSubmit={(e) => {
              e.preventDefault();
              resolveMut.mutate();
            }}
            className="p-5 sm:p-6 space-y-4"
          >
            <div>
              <h1 id={dialogTitleId} className="text-[17px] font-semibold">
                Resolve {editing.order_id}
              </h1>
              <p className="mt-1 text-[12px] text-[var(--app-secondary)]">
                {(editing.data_quality_notes || []).map(formatQualityNote).join(" · ") || "Manual review"}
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
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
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
                <label className="mb-1 block text-[13px] font-medium text-[var(--app-secondary)]">
                  Verified order date
                </label>
                <input
                  type="date"
                  value={newDate}
                  onChange={(e) => setNewDate(e.target.value)}
                  className="focus-ring h-9 w-full rounded-[8px] border border-[var(--app-border)] bg-[var(--app-bg)] px-3 font-mono text-[13px]"
                />
              </div>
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
        )}
      </dialog>
    </AppShell>
  );
}
