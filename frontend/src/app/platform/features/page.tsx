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
import { type ApiEnvelope, apiFetch } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { formatCategory } from "@/lib/labels";

const GLOBAL_STATE_OPTIONS = [
  { value: "", label: "All states" },
  { value: "true", label: "Global ON" },
  { value: "false", label: "Global OFF" },
];

export default function PlatformFeaturesPage() {
  const auth = useAuth();
  const qc = useQueryClient();
  const [search, setSearch] = useState("");
  const [category, setCategory] = useState("");
  const [globalState, setGlobalState] = useState("");
  const debouncedSearch = useDebouncedValue(search, 250);
  const pager = useCursorPagination(JSON.stringify([category, globalState, debouncedSearch]), 10);

  const { data, isLoading, isFetching } = useQuery({
    queryKey: ["platform-features", category, globalState, debouncedSearch, pager.cursor, pager.direction],
    queryFn: () => {
      const params = pager.applyToParams(new URLSearchParams());
      if (category) params.set("category", category);
      if (globalState) params.set("global_enabled", globalState);
      if (debouncedSearch.trim()) params.set("q", debouncedSearch.trim());
      return apiFetch<ApiEnvelope<any>>(`/api/v1/platform/features?${params.toString()}`);
    },
    enabled: !auth.loading && Boolean(auth.user),
    placeholderData: keepPreviousData,
  });

  const globalMut = useMutation({
    mutationFn: ({ id, global_enabled }: { id: string; global_enabled: boolean }) =>
      apiFetch(`/api/v1/platform/features/${id}/global`, {
        method: "PATCH",
        body: JSON.stringify({ global_enabled }),
      }),
    onSuccess: () => {
      toast.success("Global feature flag updated");
      qc.invalidateQueries({ queryKey: ["platform-features"] });
    },
  });

  const tenantMut = useMutation({
    mutationFn: ({ id, tenant_id, enabled }: { id: string; tenant_id: string; enabled: boolean | null }) =>
      apiFetch(`/api/v1/platform/features/${id}/tenant`, {
        method: "PATCH",
        body: JSON.stringify({ tenant_id, enabled, reason: "Platform admin override" }),
      }),
    onSuccess: () => {
      toast.success("Brand override saved");
      qc.invalidateQueries({ queryKey: ["platform-features"] });
    },
  });

  const features = data?.data?.features || [];
  const tenants = data?.data?.tenants || [];
  const categories: string[] = data?.data?.categories || data?.meta?.pagination?.categories || [];
  const pagination = data?.meta?.pagination;
  const categoryOptions = [
    { value: "", label: "All categories" },
    ...categories.map((c) => ({ value: c, label: formatCategory(c) })),
  ];
  const hasFilters = Boolean(search.trim() || category || globalState);

  return (
    <AppShell
      mode="platform"
      title="Feature flags"
      subtitle="4-layer control: Global -> Plan -> Brand Override -> Role RBAC"
    >
      <TableToolbar
        searchValue={search}
        onSearchChange={setSearch}
        searchPlaceholder="Search feature key, name, description"
        hasActiveFilters={hasFilters}
        onReset={() => {
          setSearch("");
          setCategory("");
          setGlobalState("");
        }}
        filters={
          <>
            <SelectDropdown
              ariaLabel="Filter by feature category"
              className="w-full sm:w-40"
              value={category}
              onChange={setCategory}
              options={categoryOptions}
            />
            <SelectDropdown
              ariaLabel="Filter by global state"
              className="w-full sm:w-36"
              value={globalState}
              onChange={setGlobalState}
              options={GLOBAL_STATE_OPTIONS}
            />
          </>
        }
      />

      <div
        tabIndex={0}
        role="region"
        aria-label="Feature flags matrix"
        className="focus-ring overflow-x-auto rounded-[12px] border border-[var(--app-border)] bg-[var(--app-card)]"
      >
        <table className="w-full text-left text-[13.5px]">
          <thead className="border-b border-[var(--app-border)] bg-[var(--app-raised)]/35 text-[var(--app-secondary)]">
            <tr>
              <th className="whitespace-nowrap px-5 py-3.5 font-medium">Feature</th>
              <th className="whitespace-nowrap px-5 py-3.5 font-medium text-center">Global</th>
              {tenants.map((t: any) => (
                <th key={t.id} className="whitespace-nowrap px-5 py-3.5 font-medium text-center">
                  {t.name}
                </th>
              ))}
            </tr>
          </thead>
          <tbody className="divide-y divide-[var(--app-border)]">
            {isLoading ? (
              <tr>
                <td colSpan={2 + tenants.length} className="px-5 py-8 text-center text-[var(--app-muted)]">
                  Loading feature matrix...
                </td>
              </tr>
            ) : features.length === 0 ? (
              <tr>
                <td colSpan={2 + tenants.length} className="px-5 py-8 text-center text-[var(--app-secondary)]">
                  No feature flags match the current search or filters.
                </td>
              </tr>
            ) : (
              features.map((f: any) => (
                <tr key={f.id} className="hover:bg-[var(--app-raised)]/50">
                  <td className="px-5 py-3.5">
                    <p className="font-medium text-[var(--app-ink)]" title={f.key}>
                      {f.name}
                    </p>
                    <p className="text-[12px] text-[var(--app-secondary)]">
                      {formatCategory(f.category)}
                      {f.description ? ` · ${f.description}` : ""}
                    </p>
                  </td>
                  <td className="whitespace-nowrap px-5 py-3.5 text-center">
                    <button
                      type="button"
                      onClick={() => globalMut.mutate({ id: f.id, global_enabled: !f.global_enabled })}
                      className={`h-8 rounded-[6px] border px-3 font-mono text-[12px] font-medium ${
                        f.global_enabled
                          ? "border-[var(--accent)]/40 bg-[var(--accent-soft)] text-[var(--accent-text)]"
                          : "border-[var(--app-border)] bg-[var(--app-raised)] text-[var(--app-secondary)]"
                      }`}
                    >
                      {f.global_enabled ? "ON" : "OFF"}
                    </button>
                  </td>
                  {tenants.map((t: any) => {
                    const ov = f.tenant_overrides?.[t.id];
                    const label = ov === null || ov === undefined ? "Inherit" : ov ? "Force ON" : "Force OFF";
                    const nextVal = ov === null || ov === undefined ? false : ov === false ? true : null;
                    return (
                      <td key={t.id} className="whitespace-nowrap px-5 py-3.5 text-center">
                        <button
                          type="button"
                          onClick={() => tenantMut.mutate({ id: f.id, tenant_id: t.id, enabled: nextVal })}
                          className="h-8 rounded-[6px] border border-[var(--app-border)] bg-[var(--app-bg)] px-3 font-mono text-[12px] font-medium text-[var(--app-secondary)] hover:bg-[var(--app-raised)] hover:text-[var(--app-ink)]"
                        >
                          {label}
                        </button>
                      </td>
                    );
                  })}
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
    </AppShell>
  );
}
