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
import { ReceiptStamp, TableSkeleton } from "@/components/ui/primitives";
import { type ApiEnvelope, apiFetch } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { formatAction, formatActorType, formatResourceType } from "@/lib/labels";

const ACTOR_TYPE_OPTIONS = [
  { value: "", label: "All actors" },
  { value: "ai", label: "AI" },
  { value: "human", label: "Human" },
  { value: "system", label: "System" },
  { value: "worker", label: "Worker" },
  { value: "red_team", label: "Red Team" },
];

export default function TenantAuditPage() {
  const auth = useAuth();
  const [search, setSearch] = useState("");
  const [actorType, setActorType] = useState("");
  const [resourceType, setResourceType] = useState("");
  const [expandedId, setExpandedId] = useState<string | null>(null);
  const debouncedSearch = useDebouncedValue(search, 250);
  const pager = useCursorPagination(
    JSON.stringify([auth.activeTenantSlug, actorType, resourceType, debouncedSearch]),
    10
  );

  const { data, isLoading, isFetching } = useQuery({
    queryKey: [
      "tenant-audit",
      auth.activeTenantSlug,
      actorType,
      resourceType,
      debouncedSearch,
      pager.cursor,
      pager.direction,
    ],
    queryFn: () => {
      const params = pager.applyToParams(new URLSearchParams());
      if (actorType) params.set("actor_type", actorType);
      if (resourceType) params.set("resource_type", resourceType);
      if (debouncedSearch.trim()) params.set("q", debouncedSearch.trim());
      return apiFetch<ApiEnvelope<any[]>>(`/api/v1/tenants/current/audit?${params.toString()}`);
    },
    enabled: !auth.loading && Boolean(auth.user),
    placeholderData: keepPreviousData,
  });

  const logs = data?.data || [];
  const pagination = data?.meta?.pagination;
  const resourceTypes: string[] = pagination?.resource_types || [];
  const resourceOptions = [
    { value: "", label: "All resources" },
    ...resourceTypes.map((r) => ({ value: r, label: formatResourceType(r) })),
  ];
  const hasFilters = Boolean(search.trim() || actorType || resourceType);

  return (
    <AppShell mode="tenant" title="Audit trail" subtitle="Click any row to inspect exact decision inputs & outputs">
      <TableToolbar
        searchValue={search}
        onSearchChange={setSearch}
        searchPlaceholder="Search action, actor, resource, policy"
        hasActiveFilters={hasFilters}
        onReset={() => {
          setSearch("");
          setActorType("");
          setResourceType("");
        }}
        filters={
          <>
            <SelectDropdown
              ariaLabel="Filter by actor type"
              className="w-full sm:w-36"
              value={actorType}
              onChange={setActorType}
              options={ACTOR_TYPE_OPTIONS}
            />
            <SelectDropdown
              ariaLabel="Filter by resource type"
              className="w-full sm:w-44"
              value={resourceType}
              onChange={setResourceType}
              options={resourceOptions}
            />
          </>
        }
      />

      {isLoading ? (
        <TableSkeleton rows={6} />
      ) : (
        <>
          {/* Mobile expandable cards */}
          <div className="space-y-3 md:hidden">
            {logs.length === 0 ? (
              <div className="rounded-[12px] border border-[var(--app-border)] bg-[var(--app-card)] p-6 text-center text-[13.5px] text-[var(--app-secondary)]">
                No audit entries match the current search or filters.
              </div>
            ) : (
              logs.map((l: any) => {
                const open = expandedId === l.id;
                return (
                  <div
                    key={l.id}
                    className="rounded-[12px] border border-[var(--app-border)] bg-[var(--app-card)] p-4 space-y-2.5"
                  >
                    <button
                      type="button"
                      aria-expanded={open}
                      onClick={() => setExpandedId(open ? null : l.id)}
                      className="focus-ring flex w-full items-start justify-between gap-2 text-left"
                    >
                      <div className="min-w-0">
                        <p className="text-[13.5px] font-medium text-[var(--app-ink)] break-words" title={l.action}>
                          {formatAction(l.action)}
                        </p>
                        <p className="text-[12px] text-[var(--app-secondary)] break-all">
                          {formatActorType(l.actor_type)} · {l.actor_id} · {l.resource_id}
                        </p>
                      </div>
                      <span className="shrink-0 pt-0.5 text-[var(--app-secondary)]">
                        {open ? <ChevronDown className="h-4 w-4" aria-hidden="true" /> : <ChevronRight className="h-4 w-4" aria-hidden="true" />}
                      </span>
                    </button>
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <ReceiptStamp
                        text={`${l.policy_version_tag ? `pol:${l.policy_version_tag} · ` : ""}${l.latency_ms}ms · $${Number(
                          l.cost_usd || 0
                        ).toFixed(4)}`}
                      />
                      <span className="font-mono text-[11px] text-[var(--app-muted)] tabular-nums">
                        {new Date(l.created_at).toLocaleString()}
                      </span>
                    </div>
                    {open && (
                      <div className="space-y-3 pt-2 border-t border-[var(--app-border)]">
                        <div>
                          <p className="mb-1 text-[11.5px] font-medium text-[var(--app-secondary)]">Request inputs</p>
                          <pre className="overflow-x-auto rounded-[8px] border border-[var(--app-border)] bg-[var(--app-bg)] p-2.5 font-mono text-[11.5px]">
                            {JSON.stringify(l.inputs_json || {}, null, 2)}
                          </pre>
                        </div>
                        <div>
                          <p className="mb-1 text-[11.5px] font-medium text-[var(--app-secondary)]">Decision outputs</p>
                          <pre className="overflow-x-auto rounded-[8px] border border-[var(--app-border)] bg-[var(--app-bg)] p-2.5 font-mono text-[11.5px]">
                            {JSON.stringify(l.outputs_json || {}, null, 2)}
                          </pre>
                        </div>
                      </div>
                    )}
                  </div>
                );
              })
            )}
          </div>

          <div
            tabIndex={0}
            role="region"
            aria-label="Audit trail table"
            className="focus-ring hidden md:block overflow-x-auto rounded-[12px] border border-[var(--app-border)] bg-[var(--app-card)]"
          >
            <table className="w-full text-left text-[13.5px]">
              <thead className="sticky top-0 border-b border-[var(--app-border)] bg-[var(--app-raised)]/45 text-[var(--app-secondary)]">
                <tr>
                  <th scope="col" className="w-10 px-4 py-3.5" aria-label="Expand" />
                  <th scope="col" className="whitespace-nowrap px-4 py-3.5 font-medium">Action</th>
                  <th scope="col" className="whitespace-nowrap px-4 py-3.5 font-medium">Actor</th>
                  <th scope="col" className="whitespace-nowrap px-4 py-3.5 font-medium">Resource</th>
                  <th scope="col" className="whitespace-nowrap px-4 py-3.5 font-medium">Stamp</th>
                  <th scope="col" className="whitespace-nowrap px-5 py-3.5 font-medium text-right">When</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--app-border)]">
                {logs.length === 0 ? (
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
                            <button
                              type="button"
                              aria-expanded={open}
                              aria-label={`Toggle details for ${l.action}`}
                              onClick={(e) => {
                                e.stopPropagation();
                                setExpandedId(open ? null : l.id);
                              }}
                              className="focus-ring inline-flex h-6 w-6 items-center justify-center rounded-[5px]"
                            >
                              {open ? <ChevronDown className="h-4 w-4" aria-hidden="true" /> : <ChevronRight className="h-4 w-4" aria-hidden="true" />}
                            </button>
                          </td>
                          <td className="whitespace-nowrap px-4 py-3.5 font-medium text-[var(--app-ink)]" title={l.action}>
                            {formatAction(l.action)}
                          </td>
                          <td className="px-4 py-3.5 text-[var(--app-secondary)]">
                            {formatActorType(l.actor_type)} · {l.actor_id}
                          </td>
                          <td className="whitespace-nowrap px-4 py-3.5 font-mono text-[var(--app-secondary)]">{l.resource_id}</td>
                          <td className="whitespace-nowrap px-4 py-3.5">
                            <ReceiptStamp
                              text={`${l.policy_version_tag ? `pol:${l.policy_version_tag} · ` : ""}${l.latency_ms}ms · $${Number(
                                l.cost_usd || 0
                              ).toFixed(4)}`}
                            />
                          </td>
                          <td className="whitespace-nowrap px-5 py-3.5 text-right font-mono text-[12px] text-[var(--app-secondary)] tabular-nums">
                            {new Date(l.created_at).toLocaleString()}
                          </td>
                        </tr>
                        {open && (
                          <tr className="bg-[var(--app-bg)]">
                            <td colSpan={6} className="px-6 py-4">
                              <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
                                <div>
                                  <p className="mb-1.5 text-[12px] font-medium text-[var(--app-secondary)]">
                                    Request inputs
                                  </p>
                                  <pre className="overflow-x-auto rounded-[8px] border border-[var(--app-border)] bg-[var(--app-card)] p-3 font-mono text-[12px] text-[var(--app-ink)]">
                                    {JSON.stringify(l.inputs_json || {}, null, 2)}
                                  </pre>
                                </div>
                                <div>
                                  <p className="mb-1.5 text-[12px] font-medium text-[var(--app-secondary)]">
                                    Decision outputs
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
        </>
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
