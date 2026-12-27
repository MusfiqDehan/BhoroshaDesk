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
import { ReceiptStamp, TableSkeleton } from "@/components/ui/primitives";
import { type ApiEnvelope, apiFetch } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { formatRuleEntry } from "@/lib/labels";

function toLocalDateTimeInput(d: Date): string {
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

const POLICY_STATUS_OPTIONS = [
  { value: "all", label: "All status" },
  { value: "active", label: "Active" },
  { value: "scheduled", label: "Scheduled" },
  { value: "inactive", label: "Inactive" },
];

export default function PoliciesPage() {
  const auth = useAuth();
  const qc = useQueryClient();
  const [title, setTitle] = useState("");
  const [contentMd, setContentMd] = useState("");
  const [effectiveFrom, setEffectiveFrom] = useState(() => toLocalDateTimeInput(new Date()));
  const [status, setStatus] = useState("all");
  const [search, setSearch] = useState("");
  const debouncedSearch = useDebouncedValue(search, 250);
  const pager = useCursorPagination(JSON.stringify([auth.activeTenantSlug, status, debouncedSearch]), 10);

  const { data, isLoading, isFetching } = useQuery({
    queryKey: ["tenant-policies", auth.activeTenantSlug, status, debouncedSearch, pager.cursor, pager.direction],
    queryFn: () => {
      const params = pager.applyToParams(new URLSearchParams());
      params.set("status", status);
      if (debouncedSearch.trim()) params.set("q", debouncedSearch.trim());
      return apiFetch<ApiEnvelope<any[]>>(`/api/v1/tenants/current/policies?${params.toString()}`);
    },
    enabled: !auth.loading && Boolean(auth.user),
    placeholderData: keepPreviousData,
  });

  const publishMut = useMutation({
    mutationFn: () =>
      apiFetch("/api/v1/tenants/current/policies", {
        method: "POST",
        body: JSON.stringify({
          title,
          content_md: contentMd,
          effective_from: new Date(effectiveFrom).toISOString(),
          structured_rules: {},
        }),
      }),
    onSuccess: (res: any) => {
      toast.success(`Published ${res.data.version_tag} — active without redeploy`);
      setTitle("");
      setContentMd("");
      qc.invalidateQueries({ queryKey: ["tenant-policies"] });
    },
    onError: (err: any) => toast.error(err.message),
  });

  const policies = data?.data || [];
  const pagination = data?.meta?.pagination;
  const hasFilters = Boolean(search.trim() || status !== "all");
  const canWrite = auth.hasPermission("policies.write");

  return (
    <AppShell mode="tenant" title="Brand policies" subtitle="Versioned with effective dates — zero redeploy">
      <div
        className={
          canWrite
            ? "grid grid-cols-1 items-start gap-6 xl:grid-cols-[minmax(0,1fr)_minmax(360px,420px)]"
            : "w-full"
        }
      >
        <div className="min-w-0">
          <TableToolbar
            searchValue={search}
            onSearchChange={setSearch}
            searchPlaceholder="Search title, tag, or markdown"
            hasActiveFilters={hasFilters}
            onReset={() => {
              setSearch("");
              setStatus("all");
            }}
            filters={
              <SelectDropdown
                ariaLabel="Filter by policy status"
                className="w-full sm:w-36"
                value={status}
                onChange={setStatus}
                options={POLICY_STATUS_OPTIONS}
              />
            }
          />

          <div className="space-y-4">
            {isLoading ? (
              <TableSkeleton rows={3} />
            ) : policies.length === 0 ? (
              <div className="rounded-[12px] border border-[var(--app-border)] bg-[var(--app-card)] p-8 text-center text-[14px] text-[var(--app-secondary)]">
                No policies match the current search or filters.
              </div>
            ) : (
              policies.map((p: any) => (
                <div key={p.id} className="rounded-[12px] border border-[var(--app-border)] bg-[var(--app-card)] p-4 sm:p-5">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <h2 className="text-[15px] font-medium">{p.title}</h2>
                    <ReceiptStamp text={`${p.version_tag} · sha:${p.checksum.slice(0, 8)}`} />
                  </div>
                  <p className="mt-1 font-mono text-[12px] text-[var(--app-muted)]">
                    Effective from {new Date(p.effective_from).toUTCString()}
                  </p>
                  <pre className="mt-3 whitespace-pre-wrap rounded-[8px] bg-[var(--app-raised)] p-3.5 font-sans text-[13px] leading-6 text-[var(--app-secondary)]">
                    {p.content_md}
                  </pre>
                  {p.structured_rules && Object.keys(p.structured_rules).length > 0 && (
                    <div className="mt-3 flex flex-wrap gap-1.5">
                      {Object.entries(p.structured_rules).map(([rk, rv]) => (
                        <ReceiptStamp key={rk} text={formatRuleEntry(rk, rv)} />
                      ))}
                    </div>
                  )}
                </div>
              ))
            )}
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

        {canWrite && (
          <form
            onSubmit={(e) => {
              e.preventDefault();
              publishMut.mutate();
            }}
            className="h-fit xl:sticky xl:top-20 rounded-[12px] border border-[var(--app-border)] bg-[var(--app-card)] p-5 space-y-4"
          >
            <h2 className="text-[15px] font-medium">Publish new policy version</h2>
            <div>
              <label className="mb-1 block text-[12px] text-[var(--app-muted)]">Title</label>
              <input
                required
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                placeholder="Eid Return Extension Notice"
                className="focus-ring h-9 w-full rounded-[8px] border border-[var(--app-border)] bg-[var(--app-bg)] px-3 text-[13px]"
              />
            </div>
            <div>
              <label className="mb-1 block text-[12px] text-[var(--app-muted)]">Effective date (your local time)</label>
              <input
                type="datetime-local"
                required
                value={effectiveFrom}
                onChange={(e) => setEffectiveFrom(e.target.value)}
                className="focus-ring h-9 w-full rounded-[8px] border border-[var(--app-border)] bg-[var(--app-bg)] px-3 font-mono text-[13px]"
              />
              {effectiveFrom && !Number.isNaN(new Date(effectiveFrom).getTime()) && (
                <p className="mt-1 font-mono text-[11px] text-[var(--app-muted)]">
                  Stored UTC: {new Date(effectiveFrom).toISOString()}
                </p>
              )}
            </div>
            <div>
              <label className="mb-1 block text-[12px] text-[var(--app-muted)]">Policy markdown</label>
              <textarea
                required
                rows={7}
                value={contentMd}
                onChange={(e) => setContentMd(e.target.value)}
                placeholder="- Returns: accepted within 14 days during Eid..."
                className="focus-ring w-full rounded-[8px] border border-[var(--app-border)] bg-[var(--app-bg)] p-3 text-[13px]"
              />
            </div>
            <button
              type="submit"
              disabled={publishMut.isPending}
              className="h-9 w-full rounded-[8px] bg-[var(--accent)] text-[13px] font-medium text-[var(--accent-ink)] hover:bg-[var(--accent-hover)] disabled:opacity-60"
            >
              {publishMut.isPending ? "Publishing..." : "Publish version"}
            </button>
          </form>
        )}
      </div>
    </AppShell>
  );
}
