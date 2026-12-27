"use client";

import React, { useState } from "react";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { AppShell } from "@/components/app-shell";
import {
  CursorPagination,
  TableToolbar,
  useCursorPagination,
  useDebouncedValue,
} from "@/components/ui/data-controls";
import { SelectDropdown } from "@/components/ui/form-controls";
import { type ApiEnvelope, apiFetch } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { formatPermission, formatScope } from "@/lib/labels";

const SCOPE_OPTIONS = [
  { value: "all", label: "All scopes" },
  { value: "platform", label: "Platform" },
  { value: "tenant", label: "Brand" },
];

export default function PlatformRbacPage() {
  const auth = useAuth();
  const [search, setSearch] = useState("");
  const [scope, setScope] = useState("all");
  const debouncedSearch = useDebouncedValue(search, 250);
  const pager = useCursorPagination(JSON.stringify([scope, debouncedSearch]), 10);

  const { data, isLoading, isFetching } = useQuery({
    queryKey: ["platform-rbac", scope, debouncedSearch, pager.cursor, pager.direction],
    queryFn: () => {
      const params = pager.applyToParams(new URLSearchParams());
      params.set("scope", scope);
      if (debouncedSearch.trim()) params.set("q", debouncedSearch.trim());
      return apiFetch<ApiEnvelope<any>>(`/api/v1/platform/rbac?${params.toString()}`);
    },
    enabled: !auth.loading && Boolean(auth.user),
    placeholderData: keepPreviousData,
  });

  const roles = data?.data?.roles || [];
  const pagination = data?.meta?.pagination;
  const hasFilters = Boolean(search.trim() || scope !== "all");

  return (
    <AppShell mode="platform" title="RBAC matrix" subtitle="Platform and brand-scoped roles & permissions">
      <TableToolbar
        searchValue={search}
        onSearchChange={setSearch}
        searchPlaceholder="Search role, code, or permission"
        hasActiveFilters={hasFilters}
        onReset={() => {
          setSearch("");
          setScope("all");
        }}
        filters={
          <SelectDropdown
            ariaLabel="Filter roles by scope"
            className="w-full sm:w-36"
            value={scope}
            onChange={setScope}
            options={SCOPE_OPTIONS}
          />
        }
      />

      {isLoading ? (
        <p className="text-[14px] text-[var(--app-secondary)]">Loading RBAC matrix...</p>
      ) : roles.length === 0 ? (
        <div className="rounded-[12px] border border-[var(--app-border)] bg-[var(--app-card)] p-8 text-center text-[14px] text-[var(--app-secondary)]">
          No roles match the current search or filters.
        </div>
      ) : (
        <div className="grid grid-cols-[repeat(auto-fill,minmax(min(100%,380px),1fr))] gap-4">
          {roles.map((r: any) => (
            <div key={r.id} className="flex flex-col rounded-[12px] border border-[var(--app-border)] bg-[var(--app-card)] p-5">
              <div className="flex items-center justify-between gap-2">
                <h3 className="text-[15px] font-medium" title={r.code}>
                  {r.name}
                </h3>
                <span className="shrink-0 rounded-[6px] border border-[var(--app-border)] bg-[var(--app-bg)] px-2 py-0.5 text-[11.5px] font-medium text-[var(--app-secondary)]">
                  {formatScope(r.scope)}
                </span>
              </div>
              <p className="mt-1.5 text-[13px] text-[var(--app-secondary)]">{r.description}</p>
              <div className="mt-3.5 flex flex-wrap gap-1.5">
                {(r.permissions || []).map((p: string) => (
                  <span
                    key={p}
                    title={p}
                    className="rounded-[6px] border border-[var(--app-border)] bg-[var(--app-raised)] px-2.5 py-0.5 text-[12px] font-medium text-[var(--app-secondary)]"
                  >
                    {formatPermission(p)}
                  </span>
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
