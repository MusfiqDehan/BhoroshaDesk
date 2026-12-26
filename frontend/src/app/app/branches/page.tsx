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

const BRANCH_STATUS_OPTIONS = [
  { value: "all", label: "All status" },
  { value: "active", label: "Active" },
  { value: "inactive", label: "Inactive" },
];

export default function BranchesPage() {
  const auth = useAuth();
  const qc = useQueryClient();
  const [code, setCode] = useState("");
  const [name, setName] = useState("");
  const [city, setCity] = useState("Dhaka");
  const [address, setAddress] = useState("");
  const [status, setStatus] = useState("all");
  const [search, setSearch] = useState("");
  const debouncedSearch = useDebouncedValue(search, 250);
  const pager = useCursorPagination(JSON.stringify([auth.activeTenantSlug, status, debouncedSearch]), 10);

  const { data, isLoading, isFetching } = useQuery({
    queryKey: ["tenant-branches", auth.activeTenantSlug, status, debouncedSearch, pager.cursor, pager.direction],
    queryFn: () => {
      const params = pager.applyToParams(new URLSearchParams());
      params.set("status", status);
      if (debouncedSearch.trim()) params.set("q", debouncedSearch.trim());
      return apiFetch<ApiEnvelope<any[]>>(`/api/v1/tenants/current/branches?${params.toString()}`);
    },
    enabled: !auth.loading && Boolean(auth.user),
    placeholderData: keepPreviousData,
  });

  const createMut = useMutation({
    mutationFn: () =>
      apiFetch("/api/v1/tenants/current/branches", {
        method: "POST",
        body: JSON.stringify({ code, name, city, address }),
      }),
    onSuccess: () => {
      toast.success("Branch added");
      setCode("");
      setName("");
      setAddress("");
      qc.invalidateQueries({ queryKey: ["tenant-branches"] });
    },
    onError: (err: any) => toast.error(err.message),
  });

  const branches = data?.data || [];
  const pagination = data?.meta?.pagination;
  const hasFilters = Boolean(search.trim() || status !== "all");
  const canManage = auth.hasPermission("branches.manage");

  return (
    <AppShell mode="tenant" title="Branches" subtitle="Physical hubs scoped under this brand">
      <div
        className={
          canManage
            ? "grid grid-cols-1 items-start gap-6 xl:grid-cols-[minmax(0,1fr)_minmax(340px,400px)]"
            : "w-full"
        }
      >
        <div className="min-w-0">
          <TableToolbar
            searchValue={search}
            onSearchChange={setSearch}
            searchPlaceholder="Search code, name, city, address"
            hasActiveFilters={hasFilters}
            onReset={() => {
              setSearch("");
              setStatus("all");
            }}
            filters={
              <SelectDropdown
                ariaLabel="Filter by branch status"
                className="w-full sm:w-36"
                value={status}
                onChange={setStatus}
                options={BRANCH_STATUS_OPTIONS}
              />
            }
          />

          {isLoading ? (
            <p className="text-[14px] text-[var(--app-secondary)]">Loading branches...</p>
          ) : branches.length === 0 ? (
            <div className="rounded-[12px] border border-[var(--app-border)] bg-[var(--app-card)] p-8 text-center text-[14px] text-[var(--app-secondary)]">
              No branches match the current search or filters.
            </div>
          ) : (
            <div className="grid grid-cols-[repeat(auto-fit,minmax(min(100%,280px),1fr))] gap-4">
              {branches.map((b: any) => (
                <div key={b.id} className="flex flex-col rounded-[12px] border border-[var(--app-border)] bg-[var(--app-card)] p-5">
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-mono text-[12px] text-[var(--app-muted)]">{b.code}</span>
                    <StatusDot tone={b.is_active ? "positive" : "neutral"} label={b.is_default ? "Default hub" : b.is_active ? "Active" : "Inactive"} />
                  </div>
                  <h3 className="mt-2.5 text-[15px] font-medium">{b.name}</h3>
                  <p className="mt-1 text-[13px] text-[var(--app-secondary)]">{b.address || b.city}</p>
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
        </div>

        {canManage && (
          <form
            onSubmit={(e) => {
              e.preventDefault();
              createMut.mutate();
            }}
            className="h-fit xl:sticky xl:top-20 rounded-[12px] border border-[var(--app-border)] bg-[var(--app-card)] p-5 space-y-4"
          >
            <h2 className="text-[15px] font-medium">Add branch hub</h2>
            <div>
              <label className="mb-1 block text-[12px] text-[var(--app-muted)]">Branch code</label>
              <input
                required
                placeholder="e.g. AUR-UTT"
                value={code}
                onChange={(e) => setCode(e.target.value)}
                className="focus-ring h-9 w-full rounded-[8px] border border-[var(--app-border)] bg-[var(--app-bg)] px-3 font-mono text-[13px]"
              />
            </div>
            <div>
              <label className="mb-1 block text-[12px] text-[var(--app-muted)]">Branch name</label>
              <input
                required
                placeholder="Uttara Flagship Hub"
                value={name}
                onChange={(e) => setName(e.target.value)}
                className="focus-ring h-9 w-full rounded-[8px] border border-[var(--app-border)] bg-[var(--app-bg)] px-3 text-[13px]"
              />
            </div>
            <div>
              <label className="mb-1 block text-[12px] text-[var(--app-muted)]">City</label>
              <input
                placeholder="Dhaka"
                value={city}
                onChange={(e) => setCity(e.target.value)}
                className="focus-ring h-9 w-full rounded-[8px] border border-[var(--app-border)] bg-[var(--app-bg)] px-3 text-[13px]"
              />
            </div>
            <div>
              <label className="mb-1 block text-[12px] text-[var(--app-muted)]">Address</label>
              <input
                placeholder="Sector 7, Uttara"
                value={address}
                onChange={(e) => setAddress(e.target.value)}
                className="focus-ring h-9 w-full rounded-[8px] border border-[var(--app-border)] bg-[var(--app-bg)] px-3 text-[13px]"
              />
            </div>
            <button
              type="submit"
              disabled={createMut.isPending}
              className="h-9 w-full rounded-[8px] bg-[var(--accent)] text-[13px] font-medium text-[var(--accent-ink)] hover:bg-[var(--accent-hover)]"
            >
              Add branch
            </button>
          </form>
        )}
      </div>
    </AppShell>
  );
}
