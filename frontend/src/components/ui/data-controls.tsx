"use client";

import React, { useCallback, useEffect, useState } from "react";
import { ChevronLeft, ChevronRight, ChevronsLeft, RotateCcw, Search, X } from "lucide-react";
import type { PaginationMeta } from "@/lib/api";
import { cn } from "@/lib/utils";

export function useDebouncedValue<T>(value: T, delayMs = 250): T {
  const [debounced, setDebounced] = useState(value);
  useEffect(() => {
    const t = window.setTimeout(() => setDebounced(value), delayMs);
    return () => window.clearTimeout(t);
  }, [value, delayMs]);
  return debounced;
}

export function useCursorPagination(resetKey: string, pageSize = 10) {
  const [state, setState] = useState<{
    key: string;
    cursor: string | null;
    direction: "next" | "prev";
    page: number;
  }>({ key: resetKey, cursor: null, direction: "next", page: 1 });

  const effective =
    state.key === resetKey ? state : { key: resetKey, cursor: null, direction: "next" as const, page: 1 };

  const goNext = useCallback(
    (nextCursor: string | null | undefined) => {
      if (!nextCursor) return;
      setState((prev) => {
        const base =
          prev.key === resetKey ? prev : { key: resetKey, cursor: null, direction: "next" as const, page: 1 };
        return { key: resetKey, cursor: nextCursor, direction: "next", page: base.page + 1 };
      });
    },
    [resetKey]
  );

  const goPrev = useCallback(
    (prevCursor: string | null | undefined) => {
      if (!prevCursor) return;
      setState((prev) => {
        const base =
          prev.key === resetKey ? prev : { key: resetKey, cursor: null, direction: "next" as const, page: 1 };
        return { key: resetKey, cursor: prevCursor, direction: "prev", page: Math.max(1, base.page - 1) };
      });
    },
    [resetKey]
  );

  const goFirst = useCallback(() => {
    setState({ key: resetKey, cursor: null, direction: "next", page: 1 });
  }, [resetKey]);

  const applyToParams = useCallback(
    (params: URLSearchParams) => {
      params.set("limit", String(pageSize));
      if (effective.cursor) {
        params.set("cursor", effective.cursor);
        params.set("direction", effective.direction);
      }
      return params;
    },
    [effective.cursor, effective.direction, pageSize]
  );

  return {
    limit: pageSize,
    cursor: effective.cursor,
    direction: effective.direction,
    page: effective.page,
    goNext,
    goPrev,
    goFirst,
    applyToParams,
  };
}

/** Standardized search + custom filter toolbar above every table/list view. */
export function TableToolbar({
  searchValue,
  onSearchChange,
  searchPlaceholder = "Search...",
  filters,
  onReset,
  hasActiveFilters = false,
  className,
}: {
  searchValue: string;
  onSearchChange: (next: string) => void;
  searchPlaceholder?: string;
  filters?: React.ReactNode;
  onReset?: () => void;
  hasActiveFilters?: boolean;
  className?: string;
}) {
  return (
    <div className={cn("mb-4 flex flex-col gap-3 sm:flex-row sm:flex-wrap sm:items-center sm:justify-between", className)}>
      <div className="relative w-full sm:min-w-[240px] sm:max-w-sm sm:flex-1">
        <Search
          className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[var(--app-muted)]"
          strokeWidth={1.75}
          aria-hidden="true"
        />
        <input
          type="search"
          value={searchValue}
          onChange={(e) => onSearchChange(e.target.value)}
          placeholder={searchPlaceholder}
          className="focus-ring h-9 w-full rounded-[8px] border border-[var(--app-border)] bg-[var(--app-card)] pl-9 pr-8 text-[13px] text-[var(--app-ink)]"
        />
        {searchValue && (
          <button
            type="button"
            onClick={() => onSearchChange("")}
            aria-label="Clear search"
            className="focus-ring absolute right-2 top-1/2 inline-flex h-5 w-5 -translate-y-1/2 items-center justify-center rounded-[5px] text-[var(--app-muted)] hover:bg-[var(--app-raised)] hover:text-[var(--app-ink)]"
          >
            <X className="h-3.5 w-3.5" strokeWidth={1.75} aria-hidden="true" />
          </button>
        )}
      </div>

      <div className="flex flex-wrap items-center gap-2 w-full sm:w-auto">
        {filters}
        {hasActiveFilters && onReset && (
          <button
            type="button"
            onClick={onReset}
            className="focus-ring inline-flex h-9 items-center gap-1.5 rounded-[8px] border border-[var(--app-border)] bg-[var(--app-card)] px-3 text-[12.5px] font-medium text-[var(--app-secondary)] hover:bg-[var(--app-raised)] hover:text-[var(--app-ink)]"
          >
            <RotateCcw className="h-3.5 w-3.5" strokeWidth={1.75} aria-hidden="true" />
            Reset
          </button>
        )}
      </div>
    </div>
  );
}

/** Cursor pagination footer with tabular counts and First/Previous/Next controls. */
export function CursorPagination({
  pagination,
  page,
  isFetching = false,
  onFirst,
  onPrev,
  onNext,
  className,
}: {
  pagination?: PaginationMeta | null;
  page: number;
  isFetching?: boolean;
  onFirst: () => void;
  onPrev: (prevCursor: string | null | undefined) => void;
  onNext: (nextCursor: string | null | undefined) => void;
  className?: string;
}) {
  if (!pagination) return null;
  const total = pagination.total ?? 0;
  const count = pagination.count ?? 0;
  const limit = pagination.limit ?? 10;
  const start = count === 0 ? 0 : (page - 1) * limit + 1;
  const end = count === 0 ? 0 : start + count - 1;
  const totalPages = Math.max(1, Math.ceil(total / limit));

  return (
    <div
      className={cn(
        "mt-4 flex flex-wrap items-center justify-between gap-3 rounded-[10px] border border-[var(--app-border)] bg-[var(--app-card)] px-5 py-3",
        className
      )}
    >
      <div className="flex flex-wrap items-center gap-2 font-mono text-[12px] text-[var(--app-secondary)] tabular-nums">
        <span>
          Page {page} of {totalPages}
        </span>
        <span className="text-[var(--app-muted)]">·</span>
        <span>
          Showing {start}–{end} of {total}
        </span>
        <span className="hidden sm:inline text-[var(--app-muted)]">·</span>
        <span className="hidden sm:inline text-[var(--app-muted)]">{limit} / page</span>
        {isFetching && <span className="text-[var(--accent-text)]">Updating…</span>}
      </div>

      <div className="flex items-center gap-1.5">
        {page > 1 && (
          <button
            type="button"
            disabled={isFetching}
            onClick={onFirst}
            aria-label="First page"
            className="focus-ring inline-flex h-8 items-center gap-1 rounded-[7px] border border-[var(--app-border)] bg-[var(--app-bg)] px-2.5 text-[12.5px] font-medium text-[var(--app-ink)] hover:bg-[var(--app-raised)] disabled:cursor-not-allowed disabled:opacity-45"
          >
            <ChevronsLeft className="h-3.5 w-3.5" strokeWidth={1.75} />
            <span className="hidden sm:inline">First</span>
          </button>
        )}
        <button
          type="button"
          disabled={!pagination.has_prev || isFetching}
          onClick={() => onPrev(pagination.prev_cursor)}
          className="focus-ring inline-flex h-8 items-center gap-1 rounded-[7px] border border-[var(--app-border)] bg-[var(--app-bg)] px-3 text-[12.5px] font-medium text-[var(--app-ink)] hover:bg-[var(--app-raised)] disabled:cursor-not-allowed disabled:opacity-45"
        >
          <ChevronLeft className="h-3.5 w-3.5" strokeWidth={1.75} />
          Previous
        </button>
        <button
          type="button"
          disabled={!pagination.has_next || isFetching}
          onClick={() => onNext(pagination.next_cursor)}
          className="focus-ring inline-flex h-8 items-center gap-1 rounded-[7px] border border-[var(--app-border)] bg-[var(--app-bg)] px-3 text-[12.5px] font-medium text-[var(--app-ink)] hover:bg-[var(--app-raised)] disabled:cursor-not-allowed disabled:opacity-45"
        >
          Next
          <ChevronRight className="h-3.5 w-3.5" strokeWidth={1.75} />
        </button>
      </div>
    </div>
  );
}
