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
import { ReceiptStamp, StatusDot } from "@/components/ui/primitives";
import { type ApiEnvelope, apiFetch, formatBDT } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { formatSeverity, formatStatus } from "@/lib/labels";

const STATUS_OPTIONS = [
  { value: "", label: "All status" },
  { value: "pending_approval", label: "Pending approval" },
  { value: "approved_queued", label: "Approved & queued" },
  { value: "auto_queued", label: "Auto-queued" },
  { value: "dispatching", label: "Dispatching" },
  { value: "completed", label: "Completed" },
  { value: "rejected", label: "Rejected" },
  { value: "failed_manual_review", label: "Failed (manual review)" },
];

const APPROVAL_OPTIONS = [
  { value: "", label: "All gates" },
  { value: "true", label: "Human approval" },
  { value: "false", label: "Auto-refund" },
];

export default function ApprovalsPage() {
  const auth = useAuth();
  const qc = useQueryClient();
  const [status, setStatus] = useState("");
  const [gate, setGate] = useState("");
  const [search, setSearch] = useState("");
  const debouncedSearch = useDebouncedValue(search, 250);
  const pager = useCursorPagination(JSON.stringify([auth.activeTenantSlug, status, gate, debouncedSearch]), 10);

  const { data, isLoading, isFetching } = useQuery({
    queryKey: [
      "tenant-refunds",
      auth.activeTenantSlug,
      status,
      gate,
      debouncedSearch,
      pager.cursor,
      pager.direction,
    ],
    queryFn: () => {
      const params = pager.applyToParams(new URLSearchParams());
      if (status) params.set("status", status);
      if (gate) params.set("requires_approval", gate);
      if (debouncedSearch.trim()) params.set("q", debouncedSearch.trim());
      return apiFetch<ApiEnvelope<any[]>>(`/api/v1/tenants/current/refunds?${params.toString()}`);
    },
    enabled: !auth.loading && Boolean(auth.user),
    refetchInterval: 12_000,
    refetchIntervalInBackground: false,
    placeholderData: keepPreviousData,
  });

  const approveMut = useMutation({
    mutationFn: (id: string) =>
      apiFetch(`/api/v1/tenants/current/refunds/${id}/approve`, { method: "POST" }),
    onSuccess: (res: any) => {
      toast.success(`Approved ${res.data.order_id} — queued with idempotency key`);
      qc.invalidateQueries({ queryKey: ["tenant-refunds"] });
      qc.invalidateQueries({ queryKey: ["tenant-dashboard"] });
    },
    onError: (err: any) => {
      toast.error(err.message || "Could not approve refund");
      qc.invalidateQueries({ queryKey: ["tenant-refunds"] });
    },
  });

  const rejectMut = useMutation({
    mutationFn: (id: string) =>
      apiFetch(`/api/v1/tenants/current/refunds/${id}/reject`, {
        method: "POST",
        body: JSON.stringify({ reason: "Rejected during manual review" }),
      }),
    onSuccess: () => {
      toast.success("Refund request rejected");
      qc.invalidateQueries({ queryKey: ["tenant-refunds"] });
    },
    onError: (err: any) => toast.error(err.message),
  });

  const rows = data?.data || [];
  const pagination = data?.meta?.pagination;
  const hasFilters = Boolean(search.trim() || status || gate);

  return (
    <AppShell mode="tenant" title="Refund approvals" subtitle="Human gate for refunds > BDT 2,000">
      <TableToolbar
        searchValue={search}
        onSearchChange={setSearch}
        searchPlaceholder="Search order ID, phone, message, reviewer"
        hasActiveFilters={hasFilters}
        onReset={() => {
          setSearch("");
          setStatus("");
          setGate("");
        }}
        filters={
          <>
            <SelectDropdown
              ariaLabel="Filter by refund status"
              className="w-full sm:w-48"
              value={status}
              onChange={setStatus}
              options={STATUS_OPTIONS}
            />
            <SelectDropdown
              ariaLabel="Filter by approval gate"
              className="w-full sm:w-40"
              value={gate}
              onChange={setGate}
              options={APPROVAL_OPTIONS}
            />
          </>
        }
      />

      {isLoading ? (
        <p className="text-[14px] text-[var(--app-muted)]">Loading refund queue...</p>
      ) : rows.length === 0 ? (
        <div className="rounded-[12px] border border-[var(--app-border)] bg-[var(--app-card)] p-8 text-center">
          <p className="text-[14px] text-[var(--app-secondary)]">
            No refund requests match the current filters. Trigger one above BDT 2,000 in the Simulator to test human
            approval.
          </p>
        </div>
      ) : (
        <div className="grid grid-cols-[repeat(auto-fit,minmax(min(100%,560px),1fr))] items-start gap-4">
          {rows.map((r: any) => {
            const tone =
              r.status === "completed"
                ? "positive"
                : r.status === "pending_approval"
                ? "warning"
                : r.status === "rejected" || r.status === "failed_manual_review"
                ? "negative"
                : "neutral";
            return (
              <div
                key={r.id}
                className="flex flex-col rounded-[12px] border border-[var(--app-border)] bg-[var(--app-card)] p-5"
              >
                <div className="flex-1 pb-4">
                  <div className="flex flex-wrap items-start justify-between gap-4">
                    <div className="min-w-0 space-y-1">
                      <div className="flex flex-wrap items-center gap-3">
                        <span className="font-mono text-[15px] font-medium">{r.order_id}</span>
                        <StatusDot tone={tone} label={formatStatus(r.status)} />
                      </div>
                      <p className="font-mono text-[12px] text-[var(--app-muted)]">
                        {r.phone_e164} · Event: {r.source_event_id || "Manual"}
                      </p>
                    </div>
                    <p className="shrink-0 font-mono text-[22px] font-medium tabular-nums">{formatBDT(r.amount_bdt)}</p>
                  </div>

                  {r.customer_message && (
                    <p className="mt-3 rounded-[8px] bg-[var(--app-raised)] px-3.5 py-2.5 text-[14px] text-[var(--app-ink)]">
                      “{r.customer_message}”
                    </p>
                  )}

                  {r.damage_assessment && (
                    <div className="mt-3 rounded-[8px] border border-[var(--app-border)] p-3.5 flex flex-wrap gap-4 items-center">
                      {r.evidence_urls?.[0] && (
                        <img
                          src={r.evidence_urls[0]}
                          alt="Damage evidence"
                          className="h-16 w-16 rounded-[6px] object-cover border border-[var(--app-border)]"
                        />
                      )}
                      <div className="min-w-0 flex-1">
                        <p className="text-[12px] font-medium text-[var(--app-ink)]">
                          Vision damage check · Severity: {formatSeverity(r.damage_assessment.severity)} (
                          {Math.round((r.damage_assessment.confidence || 0) * 100)}% confidence)
                        </p>
                        <p className="mt-0.5 text-[13px] text-[var(--app-secondary)]">{r.damage_assessment.summary}</p>
                      </div>
                    </div>
                  )}
                </div>

                <div className="mt-auto flex flex-wrap items-center justify-between gap-3 pt-3.5 border-t border-[var(--app-border)]">
                  <div className="flex flex-wrap items-center gap-2">
                    <ReceiptStamp
                      text={`pol:${r.policy_version_tag || "default"} · idemp:${(r.idempotency_key || "").slice(0, 8)}`}
                    />
                    {r.provider_refund_id && <ReceiptStamp text={`provider:${r.provider_refund_id.slice(0, 10)}`} />}
                    {r.approved_by_email && (
                      <span className="text-[12px] text-[var(--app-muted)]">Decided by {r.approved_by_email}</span>
                    )}
                  </div>

                  {r.status === "pending_approval" && auth.hasPermission("refunds.approve") && (
                    <div className="flex items-center gap-2">
                      <button
                        type="button"
                        disabled={rejectMut.isPending}
                        onClick={() => rejectMut.mutate(r.id)}
                        className="h-9 rounded-[8px] border border-[var(--app-border)] bg-[var(--app-card)] px-3.5 text-[13px] text-[var(--app-secondary)] hover:bg-[var(--app-raised)]"
                      >
                        Reject
                      </button>
                      <button
                        type="button"
                        disabled={approveMut.isPending}
                        onClick={() => approveMut.mutate(r.id)}
                        className="h-9 rounded-[8px] bg-[var(--accent)] px-4 text-[13px] font-medium text-[var(--accent-ink)] hover:bg-[var(--accent-hover)]"
                      >
                        Approve refund
                      </button>
                    </div>
                  )}
                </div>
              </div>
            );
          })}
        </div>
      )}

      <CursorPagination
        pagination={pagination}
        page={pager.page}
        isFetching={isFetching}
        onFirst={pager.goFirst}
        onPrev={pager.goPrev}
        onNext={pager.goNext}
      />
    </AppShell>
  );
}
