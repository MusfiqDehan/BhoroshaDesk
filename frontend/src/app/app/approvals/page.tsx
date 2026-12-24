"use client";

import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { AppShell } from "@/components/app-shell";
import { ReceiptStamp, StatusDot } from "@/components/ui/primitives";
import { apiFetch, formatBDT } from "@/lib/api";
import { useAuth } from "@/lib/auth";

export default function ApprovalsPage() {
  const auth = useAuth();
  const qc = useQueryClient();
  const [filter, setFilter] = useState<string>("all");

  const { data, isLoading } = useQuery({
    queryKey: ["tenant-refunds", auth.activeTenantSlug, filter],
    queryFn: () =>
      apiFetch<{ data: any[] }>(
        `/api/v1/tenants/current/refunds${filter === "all" ? "" : `?status=${filter}`}`
      ),
    enabled: !auth.loading && Boolean(auth.user),
    refetchInterval: 8_000,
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

  return (
    <AppShell mode="tenant" title="Refund approvals" subtitle="Human gate for refunds > BDT 2,000">
      <div className="mb-5 flex flex-wrap gap-2">
        {["all", "pending_approval", "approved_queued", "dispatching", "completed", "rejected"].map(
          (st) => (
            <button
              key={st}
              type="button"
              onClick={() => setFilter(st)}
              className={`h-8 rounded-[8px] border px-3 text-[13px] transition-colors ${
                filter === st
                  ? "border-[var(--app-border)] bg-[var(--app-card)] font-medium text-[var(--app-ink)]"
                  : "border-transparent text-[var(--app-secondary)] hover:bg-[var(--app-raised)]"
              }`}
            >
              {st === "all" ? "All" : st.replace(/_/g, " ")}
            </button>
          )
        )}
      </div>

      {isLoading ? (
        <p className="text-[14px] text-[var(--app-muted)]">Loading refund queue...</p>
      ) : rows.length === 0 ? (
        <div className="rounded-[12px] border border-[var(--app-border)] bg-[var(--app-card)] p-8 text-center">
          <p className="text-[14px] text-[var(--app-secondary)]">
            No refund requests in this state. Trigger one above BDT 2,000 in the Simulator to test human approval.
          </p>
        </div>
      ) : (
        <div className="space-y-4">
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
                className="rounded-[12px] border border-[var(--app-border)] bg-[var(--app-card)] p-5"
              >
                <div className="flex flex-wrap items-start justify-between gap-4">
                  <div className="space-y-1">
                    <div className="flex items-center gap-3">
                      <span className="font-mono text-[15px] font-medium">{r.order_id}</span>
                      <StatusDot tone={tone} label={r.status.replace(/_/g, " ")} />
                    </div>
                    <p className="font-mono text-[12px] text-[var(--app-muted)]">
                      {r.phone_e164} · event:{r.source_event_id || "manual"}
                    </p>
                  </div>
                  <p className="font-mono text-[22px] font-medium tabular-nums">
                    {formatBDT(r.amount_bdt)}
                  </p>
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
                        Vision damage check · severity: {r.damage_assessment.severity} (confidence{" "}
                        {Math.round((r.damage_assessment.confidence || 0) * 100)}%)
                      </p>
                      <p className="mt-0.5 text-[13px] text-[var(--app-secondary)]">
                        {r.damage_assessment.summary}
                      </p>
                    </div>
                  </div>
                )}

                <div className="mt-4 flex flex-wrap items-center justify-between gap-3 pt-3 border-t border-[var(--app-border)]">
                  <div className="flex flex-wrap items-center gap-2">
                    <ReceiptStamp
                      text={`pol:${r.policy_version_tag || "default"} · idemp:${(r.idempotency_key || "").slice(0, 8)}`}
                    />
                    {r.provider_refund_id && (
                      <ReceiptStamp text={`provider:${r.provider_refund_id.slice(0, 10)}`} />
                    )}
                    {r.approved_by_email && (
                      <span className="text-[12px] text-[var(--app-muted)]">
                        decided by {r.approved_by_email}
                      </span>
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
    </AppShell>
  );
}
