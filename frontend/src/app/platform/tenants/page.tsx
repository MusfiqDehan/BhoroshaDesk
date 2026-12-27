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
import { PasswordInput, SelectDropdown } from "@/components/ui/form-controls";
import { StatusDot } from "@/components/ui/primitives";
import { type ApiEnvelope, apiFetch, formatBDT } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { formatPlan, formatStatus } from "@/lib/labels";

const STATUS_OPTIONS = [
  { value: "", label: "All status" },
  { value: "active", label: "Active" },
  { value: "suspended", label: "Suspended" },
  { value: "read_only", label: "Read only" },
];

const HMAC_OPTIONS = [
  { value: "all", label: "All HMAC" },
  { value: "required", label: "Enforced" },
  { value: "open", label: "Open (demo)" },
];

const CATEGORY_OPTIONS = [
  { value: "fashion", label: "Fashion" },
  { value: "electronics", label: "Electronics" },
  { value: "grocery", label: "Grocery" },
  { value: "retail", label: "General retail" },
];

export default function PlatformTenantsPage() {
  const auth = useAuth();
  const qc = useQueryClient();
  const [slug, setSlug] = useState("");
  const [name, setName] = useState("");
  const [category, setCategory] = useState("retail");
  const [search, setSearch] = useState("");
  const [status, setStatus] = useState("");
  const [hmac, setHmac] = useState("all");
  const [revealedSecrets, setRevealedSecrets] = useState<Record<string, string>>({});
  const debouncedSearch = useDebouncedValue(search, 250);
  const pager = useCursorPagination(JSON.stringify([status, hmac, debouncedSearch]), 10);

  const { data, isLoading, isFetching } = useQuery({
    queryKey: ["platform-tenants", status, hmac, debouncedSearch, pager.cursor, pager.direction],
    queryFn: () => {
      const params = pager.applyToParams(new URLSearchParams());
      params.set("hmac", hmac);
      if (status) params.set("status", status);
      if (debouncedSearch.trim()) params.set("q", debouncedSearch.trim());
      return apiFetch<ApiEnvelope<any[]>>(`/api/v1/platform/tenants?${params.toString()}`);
    },
    enabled: !auth.loading && Boolean(auth.user),
    placeholderData: keepPreviousData,
  });

  const createMut = useMutation({
    mutationFn: () =>
      apiFetch("/api/v1/platform/tenants", {
        method: "POST",
        body: JSON.stringify({ slug, name, category, plan_code: "group", auto_refund_limit_bdt: 2000 }),
      }),
    onSuccess: (res: any) => {
      toast.success(`Brand ${res.data.slug} created (${res.data.subdomain})`);
      setSlug("");
      setName("");
      qc.invalidateQueries({ queryKey: ["platform-tenants"] });
      qc.invalidateQueries({ queryKey: ["platform-overview"] });
    },
    onError: (err: any) => toast.error(err.message),
  });

  const updateMut = useMutation({
    mutationFn: ({ id, payload }: { id: string; payload: any }) =>
      apiFetch(`/api/v1/platform/tenants/${id}`, {
        method: "PATCH",
        body: JSON.stringify(payload),
      }),
    onSuccess: (res: any, variables) => {
      if (res.data.new_webhook_secret) {
        setRevealedSecrets((prev) => ({ ...prev, [variables.id]: res.data.new_webhook_secret }));
        toast.success("New HMAC secret generated — reveal or copy it below.");
      } else {
        toast.success("Brand settings updated");
      }
      qc.invalidateQueries({ queryKey: ["platform-tenants"] });
      qc.invalidateQueries({ queryKey: ["platform-overview"] });
    },
    onError: (err: any) => toast.error(err.message),
  });

  const tenants = data?.data || [];
  const pagination = data?.meta?.pagination;
  const hasFilters = Boolean(search.trim() || status || hmac !== "all");

  return (
    <AppShell mode="platform" title="Brands & security" subtitle="Subdomains, refund limits & webhook HMAC controls">
      <div className="grid grid-cols-1 items-start gap-6 xl:grid-cols-[minmax(0,1fr)_minmax(340px,400px)]">
        <div className="min-w-0">
          <TableToolbar
            searchValue={search}
            onSearchChange={setSearch}
            searchPlaceholder="Search brand name, slug, subdomain"
            hasActiveFilters={hasFilters}
            onReset={() => {
              setSearch("");
              setStatus("");
              setHmac("all");
            }}
            filters={
              <>
                <SelectDropdown
                  ariaLabel="Filter brands by status"
                  className="w-full sm:w-36"
                  value={status}
                  onChange={setStatus}
                  options={STATUS_OPTIONS}
                />
                <SelectDropdown
                  ariaLabel="Filter brands by HMAC"
                  className="w-full sm:w-36"
                  value={hmac}
                  onChange={setHmac}
                  options={HMAC_OPTIONS}
                />
              </>
            }
          />

          <div className="space-y-4">
            {isLoading ? (
              <p className="text-[14px] text-[var(--app-secondary)]">Loading brands...</p>
            ) : tenants.length === 0 ? (
              <div className="rounded-[12px] border border-[var(--app-border)] bg-[var(--app-card)] p-8 text-center text-[14px] text-[var(--app-secondary)]">
                No brands match the current search or filters.
              </div>
            ) : (
              tenants.map((t: any) => {
                const freshSecret = revealedSecrets[t.id];
                return (
                  <div key={t.id} className="rounded-[12px] border border-[var(--app-border)] bg-[var(--app-card)] p-5">
                    <div className="flex flex-wrap items-start justify-between gap-4">
                      <div className="min-w-0 flex-1">
                        <div className="flex flex-wrap items-center gap-3">
                          <h3 className="text-[16px] font-medium">{t.name}</h3>
                          <StatusDot tone={t.status === "active" ? "positive" : "warning"} label={formatStatus(t.status)} />
                        </div>
                        <p className="mt-1 break-words text-[12px] text-[var(--app-muted)]">
                          <span className="font-mono">{t.subdomain}</span> · {t.branch_count}{" "}
                          {t.branch_count === 1 ? "branch" : "branches"} · {formatPlan(t.plan_code)}
                        </p>
                      </div>
                      <div className="shrink-0 text-right">
                        <p className="text-[12px] text-[var(--app-muted)]">Auto-refund limit</p>
                        <p className="font-mono text-[16px] font-medium tabular-nums">
                          {formatBDT(t.auto_refund_limit_bdt)}
                        </p>
                      </div>
                    </div>

                    {freshSecret && (
                      <div className="mt-4 rounded-[10px] border border-[var(--accent)]/35 bg-[var(--accent-soft)] p-3.5 space-y-1.5">
                        <div className="flex items-center justify-between gap-2">
                          <p className="text-[12.5px] font-medium text-[var(--accent-text)]">
                            Webhook HMAC secret (shown once — save it securely)
                          </p>
                          <button
                            type="button"
                            onClick={() =>
                              setRevealedSecrets((prev) => {
                                const next = { ...prev };
                                delete next[t.id];
                                return next;
                              })
                            }
                            className="text-[12px] text-[var(--app-secondary)] hover:text-[var(--app-ink)]"
                          >
                            Dismiss
                          </button>
                        </div>
                        <PasswordInput
                          ariaLabel="Webhook HMAC secret"
                          value={freshSecret}
                          readOnly
                          allowCopy
                          inputClassName="h-9 font-mono text-[12.5px] bg-[var(--app-card)]"
                        />
                      </div>
                    )}

                    <div className="mt-4 flex flex-wrap items-center gap-2 pt-4 border-t border-[var(--app-border)]">
                      <button
                        type="button"
                        onClick={() =>
                          updateMut.mutate({
                            id: t.id,
                            payload: { webhook_hmac_required: !t.webhook_hmac_required },
                          })
                        }
                        className="h-8 rounded-[8px] border border-[var(--app-border)] bg-[var(--app-bg)] px-3 text-[12px] hover:bg-[var(--app-raised)]"
                      >
                        HMAC: {t.webhook_hmac_required ? "Required (turn off)" : "Open (enforce)"}
                      </button>
                      <button
                        type="button"
                        onClick={() =>
                          updateMut.mutate({
                            id: t.id,
                            payload: { rotate_webhook_secret: true },
                          })
                        }
                        className="h-8 rounded-[8px] border border-[var(--app-border)] bg-[var(--app-bg)] px-3 text-[12px] hover:bg-[var(--app-raised)]"
                      >
                        Rotate secret
                      </button>
                      <button
                        type="button"
                        onClick={() =>
                          updateMut.mutate({
                            id: t.id,
                            payload: { status: t.status === "active" ? "suspended" : "active" },
                          })
                        }
                        className="h-8 rounded-[8px] border border-[var(--app-border)] bg-[var(--app-bg)] px-3 text-[12px] hover:bg-[var(--app-raised)]"
                      >
                        {t.status === "active" ? "Suspend brand" : "Activate brand"}
                      </button>
                      <button
                        type="button"
                        onClick={() =>
                          updateMut.mutate({
                            id: t.id,
                            payload: { auto_refund_limit_bdt: t.auto_refund_limit_bdt === 2000 ? 1000 : 2000 },
                          })
                        }
                        className="h-8 rounded-[8px] border border-[var(--app-border)] bg-[var(--app-bg)] px-3 text-[12px] hover:bg-[var(--app-raised)]"
                      >
                        Toggle limit (1,000 / 2,000)
                      </button>
                    </div>
                  </div>
                );
              })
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

        <form
          onSubmit={(e) => {
            e.preventDefault();
            createMut.mutate();
          }}
          className="h-fit xl:sticky xl:top-20 rounded-[12px] border border-[var(--app-border)] bg-[var(--app-card)] p-5 space-y-4"
        >
          <h2 className="text-[15px] font-medium">Provision new brand</h2>
          <div>
            <label className="mb-1 block text-[12px] text-[var(--app-muted)]">Slug</label>
            <input
              required
              pattern="^[a-z0-9-]+$"
              placeholder="e.g. zenith"
              value={slug}
              onChange={(e) => setSlug(e.target.value.toLowerCase())}
              className="focus-ring h-9 w-full rounded-[8px] border border-[var(--app-border)] bg-[var(--app-bg)] px-3 font-mono text-[13px]"
            />
          </div>
          <div>
            <label className="mb-1 block text-[12px] text-[var(--app-muted)]">Brand name</label>
            <input
              required
              placeholder="Zenith Living"
              value={name}
              onChange={(e) => setName(e.target.value)}
              className="focus-ring h-9 w-full rounded-[8px] border border-[var(--app-border)] bg-[var(--app-bg)] px-3 text-[13px]"
            />
          </div>
          <div>
            <label className="mb-1 block text-[12px] text-[var(--app-muted)]">Category</label>
            <SelectDropdown
              ariaLabel="Brand category"
              value={category}
              onChange={setCategory}
              options={CATEGORY_OPTIONS}
            />
          </div>
          <button
            type="submit"
            disabled={createMut.isPending}
            className="h-9 w-full rounded-[8px] bg-[var(--accent)] text-[13px] font-medium text-[var(--accent-ink)] hover:bg-[var(--accent-hover)]"
          >
            Create brand tenant
          </button>
        </form>
      </div>
    </AppShell>
  );
}
