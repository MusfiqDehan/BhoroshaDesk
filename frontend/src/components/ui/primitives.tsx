"use client";

import React from "react";
import { cn } from "@/lib/utils";
import { Moon, Sun } from "lucide-react";
import { useTheme } from "next-themes";

/** Signature detail: high-contrast monospace receipt stamp on every decision & audit entry. */
export function ReceiptStamp({ text, className }: { text: string; className?: string }) {
  if (!text) return null;
  return (
    <span
      className={cn(
        "inline-flex items-center rounded-[6px] border px-2.5 py-0.5 font-mono text-[12px] font-medium leading-4 tracking-[0.005em] tabular-nums",
        "border-[var(--app-border)] bg-[var(--app-raised)] text-[var(--app-secondary)]",
        className
      )}
    >
      {text}
    </span>
  );
}

/** Semantic status dot with crisp readable ink. */
export function StatusDot({
  tone = "neutral",
  label,
}: {
  tone?: "positive" | "warning" | "negative" | "neutral";
  label?: string;
}) {
  const dotColor = {
    positive: "bg-[var(--positive)]",
    warning: "bg-[var(--warning)]",
    negative: "bg-[var(--negative)]",
    neutral: "bg-[var(--app-muted)]",
  }[tone];

  return (
    <span className="inline-flex items-center gap-2 text-[13.5px] font-medium text-[var(--app-ink)]">
      <span className={cn("h-2 w-2 rounded-full shrink-0", dotColor)} />
      {label ? <span>{label}</span> : null}
    </span>
  );
}

/** Numbers-only stat card with strong contrast & hierarchy. */
export function StatCard({
  label,
  value,
  meta,
  accent = false,
}: {
  label: string;
  value: string;
  meta: string;
  accent?: boolean;
}) {
  return (
    <div className="flex flex-col justify-between rounded-[12px] border border-[var(--app-border)] bg-[var(--app-card)] p-5">
      <p className="text-[13.5px] font-medium text-[var(--app-secondary)]">{label}</p>
      <p
        className={cn(
          "mt-2.5 font-mono text-[30px] font-semibold leading-none tracking-[-0.02em] tabular-nums",
          accent ? "text-[var(--accent-text)]" : "text-[var(--app-ink)]"
        )}
      >
        {value}
      </p>
      <p className="mt-3 font-mono text-[12.5px] text-[var(--app-secondary)] tabular-nums">{meta}</p>
    </div>
  );
}

export function ThemeToggle({ surface = "app", className }: { surface?: "app" | "paper"; className?: string }) {
  const { resolvedTheme, setTheme } = useTheme();
  const isPaper = surface === "paper";
  return (
    <button
      type="button"
      onClick={() => setTheme(resolvedTheme === "dark" ? "light" : "dark")}
      aria-label="Toggle light and dark theme"
      title="Toggle light / dark theme"
      className={cn(
        "focus-ring inline-flex h-9 w-9 items-center justify-center rounded-[8px] border transition-colors duration-150",
        isPaper
          ? "border-[var(--paper-border)] bg-[var(--paper-card)] text-[var(--paper-ink)] hover:bg-[var(--paper-raised)]"
          : "border-[var(--app-border)] bg-[var(--app-card)] text-[var(--app-ink)] hover:bg-[var(--app-raised)]",
        className
      )}
    >
      <Sun className="h-4 w-4 dark:hidden" strokeWidth={1.75} aria-hidden="true" />
      <Moon className="hidden h-4 w-4 dark:block" strokeWidth={1.75} aria-hidden="true" />
    </button>
  );
}

/** Crisp, zero-layout-shift loading skeletons for fast perceived performance. */
export function SkeletonBlock({ className }: { className?: string }) {
  return (
    <div
      aria-hidden="true"
      className={cn("animate-pulse rounded-[8px] bg-[var(--app-raised)]/80", className)}
    />
  );
}

export function StatCardsSkeleton({ count = 4 }: { count?: number }) {
  return (
    <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4" aria-busy="true">
      {Array.from({ length: count }).map((_, idx) => (
        <div key={idx} className="rounded-[12px] border border-[var(--app-border)] bg-[var(--app-card)] p-5 space-y-3">
          <SkeletonBlock className="h-3.5 w-28" />
          <SkeletonBlock className="h-8 w-24" />
          <SkeletonBlock className="h-3 w-36" />
        </div>
      ))}
    </div>
  );
}

export function TableSkeleton({ rows = 5 }: { rows?: number }) {
  return (
    <div
      aria-busy="true"
      className="rounded-[12px] border border-[var(--app-border)] bg-[var(--app-card)] p-5 space-y-3"
    >
      <SkeletonBlock className="h-4 w-48" />
      <div className="space-y-2.5 pt-2">
        {Array.from({ length: rows }).map((_, idx) => (
          <SkeletonBlock key={idx} className="h-10 w-full" />
        ))}
      </div>
    </div>
  );
}
