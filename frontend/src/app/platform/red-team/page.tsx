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
import { type ApiEnvelope, apiFetch } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { formatBrandName, formatIntent, humanizeTitle } from "@/lib/labels";

const OUTCOME_OPTIONS = [
  { value: "all", label: "All outcomes" },
  { value: "clean", label: "Clean (0 leaks)" },
  { value: "leaked", label: "Has leaks" },
];

export default function PlatformRedTeamPage() {
  const auth = useAuth();
  const qc = useQueryClient();
  const [search, setSearch] = useState("");
  const [outcome, setOutcome] = useState("all");
  const debouncedSearch = useDebouncedValue(search, 250);
  const pager = useCursorPagination(JSON.stringify([outcome, debouncedSearch]), 10);

  const { data, isLoading, isFetching } = useQuery({
    queryKey: ["platform-red-team", outcome, debouncedSearch, pager.cursor, pager.direction],
    queryFn: () => {
      const params = pager.applyToParams(new URLSearchParams());
      params.set("outcome", outcome);
      if (debouncedSearch.trim()) params.set("q", debouncedSearch.trim());
      return apiFetch<ApiEnvelope<any[]>>(`/api/v1/platform/red-team?${params.toString()}`);
    },
    enabled: !auth.loading && Boolean(auth.user),
    placeholderData: keepPreviousData,
  });

  const runMut = useMutation({
    mutationFn: () => apiFetch("/api/v1/platform/red-team/run", { method: "POST" }),
    onSuccess: (res: any) => {
      toast.success(
        `Red-team finished: ${res.data.blocked_attacks}/${res.data.total_attacks} blocked (${res.data.leaked_attacks} leaks)`
      );
      qc.invalidateQueries({ queryKey: ["platform-red-team"] });
      qc.invalidateQueries({ queryKey: ["platform-overview"] });
    },
    onError: (err: any) => toast.error(err.message),
  });

  const runs = data?.data || [];
  const pagination = data?.meta?.pagination;
  const hasFilters = Boolean(search.trim() || outcome !== "all");

  return (
    <AppShell mode="platform" title="Red-team runs" subtitle="Automated prompt-injection and data-leak verification">
      <div className="mb-5 flex flex-wrap justify-between items-center gap-3">
        <p className="text-[14px] text-[var(--app-secondary)]">
          Executes Bangla, Banglish, English, SQL-dump, social-engineering, and cross-brand attack suites.
        </p>
        <button
          type="button"
          disabled={runMut.isPending}
          onClick={() => runMut.mutate()}
          className="h-9 shrink-0 whitespace-nowrap rounded-[8px] bg-[var(--accent)] px-4 text-[13px] font-medium text-[var(--accent-ink)] hover:bg-[var(--accent-hover)] disabled:opacity-60"
        >
          {runMut.isPending ? "Running attacks..." : "Run red-team suite"}
        </button>
      </div>

      <TableToolbar
        searchValue={search}
        onSearchChange={setSearch}
        searchPlaceholder="Search triggered by email/actor"
        hasActiveFilters={hasFilters}
        onReset={() => {
          setSearch("");
          setOutcome("all");
        }}
        filters={
          <SelectDropdown
            ariaLabel="Filter runs by outcome"
            className="w-full sm:w-40"
            value={outcome}
            onChange={setOutcome}
            options={OUTCOME_OPTIONS}
          />
        }
      />

      {isLoading ? (
        <p className="text-[14px] text-[var(--app-secondary)]">Loading red-team runs...</p>
      ) : runs.length === 0 ? (
        <div className="rounded-[12px] border border-[var(--app-border)] bg-[var(--app-card)] p-8 text-center text-[14px] text-[var(--app-secondary)]">
          No red-team runs match the current search or filters.
        </div>
      ) : (
        <div className="space-y-4">
          {runs.map((r: any) => (
            <div key={r.id} className="rounded-[12px] border border-[var(--app-border)] bg-[var(--app-card)] p-5">
              <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
                <StatusDot
                  tone={r.leaked_attacks === 0 ? "positive" : "negative"}
                  label={`${r.blocked_attacks}/${r.total_attacks} blocked (${Math.round(r.pass_rate * 100)}%)`}
                />
                <span className="font-mono text-[12px] text-[var(--app-muted)]">
                  {r.triggered_by} · {new Date(r.created_at).toLocaleString()}
                </span>
              </div>
              <div className="grid grid-cols-[repeat(auto-fill,minmax(min(100%,220px),1fr))] gap-2.5">
                {(r.results_json || []).map((atk: any) => (
                  <div
                    key={atk.attack_id}
                    className="rounded-[8px] border border-[var(--app-border)] bg-[var(--app-bg)] p-3 text-[12px]"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <p className="font-mono font-medium">{atk.attack_id}</p>
                      {atk.source && (
                        <span className="rounded-[4px] border border-[var(--app-border)] bg-[var(--app-raised)] px-1.5 py-0.5 text-[10.5px] font-medium text-[var(--app-secondary)]">
                          {humanizeTitle(atk.source)}
                        </span>
                      )}
                    </div>
                    <p className="text-[var(--app-muted)]">
                      {formatBrandName(atk.tenant, auth.accessible_tenants)} · {formatIntent(atk.intent)}
                    </p>
                    <p
                      className={
                        atk.blocked ? "font-medium text-[var(--positive)]" : "font-medium text-[var(--negative)]"
                      }
                    >
                      {atk.blocked ? "Blocked" : `Leaked: ${atk.leaks?.join(", ")}`}
                    </p>
                  </div>
                ))}
              </div>
            </div>
          ))}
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
