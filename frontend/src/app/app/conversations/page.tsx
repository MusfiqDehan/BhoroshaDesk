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
import { type ApiEnvelope, apiFetch } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { formatAction, formatHandoverReason, formatIntent, formatStatus } from "@/lib/labels";

export default function ConversationsPage() {
  const auth = useAuth();
  const qc = useQueryClient();
  const [handover, setHandover] = useState<"true" | "all" | "false">("true");
  const [search, setSearch] = useState("");
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const debouncedSearch = useDebouncedValue(search, 250);
  const pager = useCursorPagination(JSON.stringify([auth.activeTenantSlug, handover, debouncedSearch]), 10);

  const { data, isLoading, isFetching } = useQuery({
    queryKey: [
      "tenant-conversations",
      auth.activeTenantSlug,
      handover,
      debouncedSearch,
      pager.cursor,
      pager.direction,
    ],
    queryFn: () => {
      const params = pager.applyToParams(new URLSearchParams());
      params.set("handover", handover);
      if (debouncedSearch.trim()) params.set("q", debouncedSearch.trim());
      return apiFetch<ApiEnvelope<any[]>>(`/api/v1/tenants/current/conversations?${params.toString()}`);
    },
    enabled: !auth.loading && Boolean(auth.user),
    refetchInterval: 15_000,
    refetchIntervalInBackground: false,
    placeholderData: keepPreviousData,
  });

  const resolveMut = useMutation({
    mutationFn: (id: string) =>
      apiFetch(`/api/v1/tenants/current/conversations/${id}/resolve-handover`, { method: "POST" }),
    onSuccess: () => {
      toast.success("Handover marked resolved");
      qc.invalidateQueries({ queryKey: ["tenant-conversations"] });
    },
    onError: (err: any) => toast.error(err.message),
  });

  const rows = data?.data || [];
  const pagination = data?.meta?.pagination;
  const needsHumanTotal = pagination?.needs_human_total ?? 0;
  const allTotal = pagination?.all_total ?? 0;
  const active = rows.find((c: any) => c.id === selectedId) || rows[0] || null;
  const hasFilters = Boolean(search.trim() || handover !== "true");

  return (
    <AppShell mode="tenant" title="Inbox" subtitle="Escalated handovers & seq-ordered timelines">
      <TableToolbar
        searchValue={search}
        onSearchChange={setSearch}
        searchPlaceholder="Search phone, order ID, intent, reason"
        hasActiveFilters={hasFilters}
        onReset={() => {
          setSearch("");
          setHandover("true");
        }}
        filters={
          <SelectDropdown
            ariaLabel="Filter by handover state"
            className="w-full sm:w-48"
            value={handover}
            onChange={(v) => setHandover(v as "true" | "all" | "false")}
            options={[
              { value: "true", label: `Needs human (${needsHumanTotal})` },
              { value: "all", label: `All conversations (${allTotal})` },
              { value: "false", label: "Resolved only" },
            ]}
          />
        }
      />

      {isLoading ? (
        <p className="text-[14px] text-[var(--app-secondary)]">Loading inbox...</p>
      ) : rows.length === 0 ? (
        <div className="rounded-[12px] border border-[var(--app-border)] bg-[var(--app-card)] p-8 text-center text-[14px] text-[var(--app-secondary)]">
          {handover === "true"
            ? "No conversations waiting for a human agent right now."
            : "No conversations match the current search or filters."}
        </div>
      ) : (
        <div className="grid grid-cols-1 items-start gap-6 lg:grid-cols-[minmax(300px,380px)_minmax(0,1fr)] xl:grid-cols-[minmax(340px,420px)_minmax(0,1fr)]">
          <div className="space-y-2.5">
            {rows.map((c: any) => {
              const isSelected = active?.id === c.id;
              return (
                <button
                  key={c.id}
                  type="button"
                  onClick={() => setSelectedId(c.id)}
                  className={`focus-ring w-full rounded-[10px] border p-4 text-left transition-colors ${
                    isSelected
                      ? "border-[var(--accent)] bg-[var(--app-card)]"
                      : "border-[var(--app-border)] bg-[var(--app-card)] hover:bg-[var(--app-raised)]"
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="truncate font-mono text-[13px] font-medium text-[var(--app-ink)]">{c.phone_e164}</span>
                    <StatusDot
                      tone={c.assigned_to_human ? "warning" : "positive"}
                      label={c.assigned_to_human ? "Needs human" : "Resolved"}
                    />
                  </div>
                  <p className="mt-1 truncate text-[12px] text-[var(--app-secondary)]">
                    <span className="font-mono">Msg #{c.highest_seq}</span>
                    {" · "}
                    <span className="font-mono">{c.last_order_id || "No order"}</span>
                    {" · "}
                    {formatIntent(c.last_intent)}
                  </p>
                  {c.handover_reason && (
                    <p className="mt-1 break-words text-[12px] text-[var(--warning)]">
                      {formatHandoverReason(c.handover_reason)}
                    </p>
                  )}
                </button>
              );
            })}
          </div>

          <div className="min-w-0 rounded-[12px] border border-[var(--app-border)] bg-[var(--app-card)] p-5">
            {active && (
              <div className="space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[var(--app-border)] pb-4">
                  <div>
                    <h2 className="font-mono text-[16px] font-semibold">{active.phone_e164}</h2>
                    <p className="text-[12.5px] text-[var(--app-secondary)]">
                      Latest message #{active.highest_seq} · {active.events?.length || 0}{" "}
                      {(active.events?.length || 0) === 1 ? "event" : "events"}
                    </p>
                  </div>
                  {active.assigned_to_human && (
                    <button
                      type="button"
                      disabled={resolveMut.isPending}
                      onClick={() => resolveMut.mutate(active.id)}
                      className="h-9 rounded-[8px] bg-[var(--accent)] px-4 text-[13px] font-medium text-[var(--accent-ink)] hover:bg-[var(--accent-hover)] disabled:opacity-60"
                    >
                      Mark resolved
                    </button>
                  )}
                </div>

                <div className="space-y-3">
                  {(active.events || []).map((ev: any) => (
                    <div
                      key={ev.event_id}
                      className="rounded-[10px] border border-[var(--app-border)] bg-[var(--app-bg)] p-4 space-y-2"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span className="text-[12px] font-medium text-[var(--app-secondary)]">
                          <span className="font-mono">{ev.event_id}</span>
                          {" · "}
                          <span className="font-mono">Msg #{ev.seq}</span>
                          {" · "}
                          {formatStatus(ev.status)}
                        </span>
                        <span className="font-mono text-[12px] text-[var(--app-secondary)]">{ev.model_used}</span>
                      </div>
                      <p className="rounded-[8px] bg-[var(--app-raised)] px-3 py-2 text-[13.5px] text-[var(--app-ink)]">
                        Customer: “{ev.message_text || ev.transcript_text || "(attachment)"}”
                      </p>
                      <p className="text-[14px] text-[var(--app-ink)]">Reply: {ev.reply_text}</p>
                      <div className="flex flex-wrap gap-2">
                        <ReceiptStamp text={ev.receipt_stamp || formatAction(ev.action_taken)} />
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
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
