"use client";

import React, { useState } from "react";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { ChevronDown, ChevronRight } from "lucide-react";
import { AppShell } from "@/components/app-shell";
import {
  CursorPagination,
  TableToolbar,
  useCursorPagination,
  useDebouncedValue,
} from "@/components/ui/data-controls";
import { SelectDropdown } from "@/components/ui/form-controls";
import { ReceiptStamp } from "@/components/ui/primitives";
import { type ApiEnvelope, apiFetch } from "@/lib/api";
import { useAuth } from "@/lib/auth";

const ACTOR_TYPE_OPTIONS = [
  { value: "", label: "All actors" },
  { value: "ai", label: "ai" },
  { value: "human", label: "human" },
  { value: "system", label: "system" },
  { value: "worker", label: "worker" },
  { value: "red_team", label: "red_team" },
];

export default function PlatformAuditPage() {
  const auth = useAuth();
  const [search, setSearch] = useState("");
  const [tenantSlug, setTenantSlug] = useState("");
  const [actorType, setActorType] = useState("");
  const [expandedId, setExpandedId] = useState<string | null>(null);
  const debouncedSearch = useDebouncedValue(search, 250);
  const pager = useCursorPagination(JSON.stringify([tenantSlug, actorType, debouncedSearch]), 10);

  const { data, isLoading, isFetching } = useQuery({
    queryKey: ["platform-audit", tenantSlug, actorType, debouncedSearch, pager.cursor, pager.direction],
    queryFn: () => {
      const params = pager.applyToParams(new URLSearchParams());
      if (tenantSlug) params.set("tenant_slug", tenantSlug);
      if (actorType) params.set("actor_type", actorType);
      if (debouncedSearch.trim()) params.set("q", debouncedSearch.trim());
      return apiFetch<ApiEnvelope<any[]>>(`/api/v1/platform/audit?${params.toString()}`);
    },
    enabled: !auth.loading && Boolean(auth.user),
    placeholderData: keepPreviousData,
  });

  const logs = data?.data || [];
  const pagination = data?.meta?.pagination;
  const tenantSlugs: string[] = pagination?.tenant_slugs || [];
  const tenantOptions = [
    { value: "", label: "All brands" },
    ...tenantSlugs.map((slug) => ({ value: slug, label: slug })),
  ];
  const hasFilters = Boolean(search.trim() || tenantSlug || actorType);

  return (
    <AppShell mode="platform" title="Global audit" subtitle="Click any row to inspect decision inputs & outputs">
      <TableToolbar
        searchValue={search}
        onSearchChange={setSearch}
        searchPlaceholder="Search brand, action, actor, resource"
        hasActiveFilters={hasFilters}
        onReset={() => {
          setSearch("");
          setTenantSlug("");
          setActorType("");
        }}
        filters={
          <>
            <SelectDropdown
              ariaLabel="Filter by brand"
              className="w-40"
              value={tenantSlug}
              onChange={setTenantSlug}
              options={tenantOptions}
            />
            <SelectDropdown
              ariaLabel="Filter by actor type"
              className="w-36"
              value={actorType}
              onChange={setActorType}
              options={ACTOR_TYPE_OPTIONS}
            />
          </>
        }
      />

      <div
        tabIndex={0}
        role="region"
        aria-label="Global audit trail table"
        className="focus-ring overflow-x-auto rounded-[12px] border border-[var(--app-border)] bg-[var(--app-card)]"
      >
        <table className="w-full text-left text-[13.5px]">
          <thead className="border-b border-[var(--app-border)] bg-[var(--app-raised)]/35 text-[var(--app-secondary)]">
            <tr>
              <th className="w-10 px-4 py-3.5" />
              <th className="whitespace-nowrap px-4 py-3.5 font-medium">Brand</th>
              <th className="whitespace-nowrap px-4 py-3.5 font-medium">Action</th>
              <th className="whitespace-nowrap px-4 py-3.5 font-medium">Actor</th>
              <th className="whitespace-nowrap px-4 py-3.5 font-medium">Resource</th>
              <th className="whitespace-nowrap px-5 py-3.5 font-medium text-right">Stamp</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-[var(--app-border)]">
            {isLoading ? (
              <tr>
                <td colSpan={6} className="px-5 py-8 text-center text-[var(--app-secondary)]">
                  Loading global audit trail...
                </td>
              </tr>
            ) : logs.length === 0 ? (
              <tr>
                <td colSpan={6} className="px-5 py-8 text-center text-[var(--app-secondary)]">
                  No audit entries match the current search or filters.
                </td>
              </tr>
            ) : (
              logs.map((l: any) => {
                const open = expandedId === l.id;
                return (
                  <React.Fragment key={l.id}>
                    <tr
                      onClick={() => setExpandedId(open ? null : l.id)}
                      className="cursor-pointer hover:bg-[var(--app-raised)]/60"
                    >
                      <td className="px-4 py-3.5 text-[var(--app-secondary)]">
                        {open ? <ChevronDown className="h-4 w-4" /> : <ChevronRight className="h-4 w-4" />}
                      </td>
                      <td className="whitespace-nowrap px-4 py-3.5 font-mono font-medium text-[var(--app-secondary)]">{l.tenant_slug}</td>
                      <td className="whitespace-nowrap px-4 py-3.5 font-mono text-[var(--app-ink)]">{l.action}</td>
                      <td className="px-4 py-3.5 text-[var(--app-secondary)]">
                        {l.actor_type} · {l.actor_id}
                      </td>
                      <td className="whitespace-nowrap px-4 py-3.5 font-mono text-[var(--app-secondary)]">{l.resource_id}</td>
                      <td className="whitespace-nowrap px-5 py-3.5 text-right">
                        <ReceiptStamp
                          text={`${l.policy_version_tag ? `pol:${l.policy_version_tag} · ` : ""}${l.latency_ms}ms · $${Number(
                            l.cost_usd || 0
                          ).toFixed(4)}`}
                        />
                      </td>
                    </tr>
                    {open && (
                      <tr className="bg-[var(--app-bg)]">
                        <td colSpan={6} className="px-6 py-4">
                          <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
                            <div>
                              <p className="mb-1.5 font-mono text-[12px] font-medium text-[var(--app-secondary)]">
                                inputs_json
                              </p>
                              <pre className="overflow-x-auto rounded-[8px] border border-[var(--app-border)] bg-[var(--app-card)] p-3 font-mono text-[12px] text-[var(--app-ink)]">
                                {JSON.stringify(l.inputs_json || {}, null, 2)}
                              </pre>
                            </div>
                            <div>
                              <p className="mb-1.5 font-mono text-[12px] font-medium text-[var(--app-secondary)]">
                                outputs_json
                              </p>
                              <pre className="overflow-x-auto rounded-[8px] border border-[var(--app-border)] bg-[var(--app-card)] p-3 font-mono text-[12px] text-[var(--app-ink)]">
                                {JSON.stringify(l.outputs_json || {}, null, 2)}
                              </pre>
                            </div>
                          </div>
                        </td>
                      </tr>
                    )}
                  </React.Fragment>
                );
              })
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
