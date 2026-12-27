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
import { StatusDot } from "@/components/ui/primitives";
import { type ApiEnvelope, apiFetch } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { formatRole } from "@/lib/labels";

const TEAM_STATUS_OPTIONS = [
  { value: "all", label: "All status" },
  { value: "active", label: "Active" },
  { value: "disabled", label: "Disabled" },
];

export default function TeamPage() {
  const auth = useAuth();
  const [role, setRole] = useState("");
  const [status, setStatus] = useState("all");
  const [search, setSearch] = useState("");
  const debouncedSearch = useDebouncedValue(search, 250);
  const pager = useCursorPagination(JSON.stringify([auth.activeTenantSlug, role, status, debouncedSearch]), 10);

  const { data, isLoading, isFetching } = useQuery({
    queryKey: ["tenant-team", auth.activeTenantSlug, role, status, debouncedSearch, pager.cursor, pager.direction],
    queryFn: () => {
      const params = pager.applyToParams(new URLSearchParams());
      params.set("status", status);
      if (role) params.set("role", role);
      if (debouncedSearch.trim()) params.set("q", debouncedSearch.trim());
      return apiFetch<ApiEnvelope<any[]>>(`/api/v1/tenants/current/team?${params.toString()}`);
    },
    enabled: !auth.loading && Boolean(auth.user),
    placeholderData: keepPreviousData,
  });

  const members = data?.data || [];
  const pagination = data?.meta?.pagination;
  const availableRoles: string[] = pagination?.available_roles || [];
  const roleOptions = [
    { value: "", label: "All roles" },
    ...availableRoles.map((r) => ({ value: r, label: formatRole(r) })),
  ];
  const hasFilters = Boolean(search.trim() || role || status !== "all");

  return (
    <AppShell mode="tenant" title="Brand team" subtitle="RBAC roles scoped strictly to this brand">
      <TableToolbar
        searchValue={search}
        onSearchChange={setSearch}
        searchPlaceholder="Search name or email"
        hasActiveFilters={hasFilters}
        onReset={() => {
          setSearch("");
          setRole("");
          setStatus("all");
        }}
        filters={
          <>
            <SelectDropdown
              ariaLabel="Filter by role"
              className="w-full sm:w-44"
              value={role}
              onChange={setRole}
              options={roleOptions}
            />
            <SelectDropdown
              ariaLabel="Filter by member status"
              className="w-full sm:w-36"
              value={status}
              onChange={setStatus}
              options={TEAM_STATUS_OPTIONS}
            />
          </>
        }
      />

      <div
        tabIndex={0}
        role="region"
        aria-label="Brand team table"
        className="focus-ring overflow-x-auto rounded-[12px] border border-[var(--app-border)] bg-[var(--app-card)]"
      >
        <table className="w-full text-left text-[13.5px]">
          <thead className="border-b border-[var(--app-border)] bg-[var(--app-raised)]/35 text-[var(--app-secondary)]">
            <tr>
              <th className="whitespace-nowrap px-5 py-3.5 font-medium">Name</th>
              <th className="whitespace-nowrap px-5 py-3.5 font-medium">Email</th>
              <th className="whitespace-nowrap px-5 py-3.5 font-medium">Roles</th>
              <th className="whitespace-nowrap px-5 py-3.5 font-medium">Status</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-[var(--app-border)]">
            {isLoading ? (
              <tr>
                <td colSpan={4} className="px-5 py-8 text-center text-[var(--app-secondary)]">
                  Loading team members...
                </td>
              </tr>
            ) : members.length === 0 ? (
              <tr>
                <td colSpan={4} className="px-5 py-8 text-center text-[var(--app-secondary)]">
                  No team members match the current search or filters.
                </td>
              </tr>
            ) : (
              members.map((m: any) => (
                <tr key={m.id} className="hover:bg-[var(--app-raised)]/50">
                  <td className="whitespace-nowrap px-5 py-3.5 font-medium">{m.full_name}</td>
                  <td className="whitespace-nowrap px-5 py-3.5 font-mono text-[var(--app-secondary)]">{m.email}</td>
                  <td className="px-5 py-3.5 text-[var(--app-secondary)]">
                    {(m.roles || []).map(formatRole).join(", ")}
                  </td>
                  <td className="whitespace-nowrap px-5 py-3.5">
                    <StatusDot tone={m.is_active ? "positive" : "negative"} label={m.is_active ? "Active" : "Disabled"} />
                  </td>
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
