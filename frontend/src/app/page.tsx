"use client";

import React, { useState } from "react";
import Link from "next/link";
import {
  ArrowRight,
  Check,
  Database,
  FileText,
  Mic,
  RefreshCw,
  ShieldCheck,
  Split,
} from "lucide-react";
import { ThemeToggle } from "@/components/ui/primitives";

const PLANS = [
  {
    code: "starter",
    name: "Starter Brand",
    description: "One brand launching safe Bangla, English, and Banglish order support.",
    bdt: 4900,
    usd: 45,
    features: [
      "1 brand with PostgreSQL RLS isolation",
      "Up to 2 branches and 10,000 messages/month",
      "Idempotent, crash-safe refunds",
      "Effective-dated policy updates without redeploy",
      "Gemini, DeepSeek, and local rule fallback",
    ],
  },
  {
    code: "group",
    name: "Retail Group",
    description: "Multi-brand operations with human approval queues and media checks.",
    bdt: 19900,
    usd: 179,
    highlighted: true,
    features: [
      "Up to 10 brands and 25 physical branches",
      "100,000 messages/month included",
      "Bangla & Banglish voice STT (gemini-transcribe-1)",
      "Vision damage check before refund approval",
      "Full RBAC, feature matrix, and SLA alerts",
    ],
  },
  {
    code: "enterprise",
    name: "Enterprise",
    description: "Built for 200+ brands and 1M messages a day with custom compliance SLAs.",
    bdt: 49900,
    usd: 449,
    features: [
      "Unlimited brands and branches",
      "Dedicated queue partitioning & read replicas",
      "Automated red-team CI release gate",
      "Private Cloudflare R2 bucket and SSO",
      "Webhook HMAC signing and full audit exports",
    ],
  },
];

const CAPABILITIES = [
  {
    icon: ShieldCheck,
    title: "Hard brand isolation",
    body: "Every brand row sits behind PostgreSQL Row-Level Security with a non-superuser runtime role. Even a stray SQL query cannot return another brand's order.",
  },
  {
    icon: RefreshCw,
    title: "Crash-safe refunds",
    body: "Outbox jobs carry deterministic idempotency keys and reconcile against the payment ledger before retrying, surviving timeouts and mid-flight worker kills.",
  },
  {
    icon: FileText,
    title: "Effective-dated policies",
    body: "Publish a policy notice with an effective date directly from the dashboard. Every reply logs the exact policy version applied, with zero redeployment.",
  },
  {
    icon: Mic,
    title: "Bangla, English & Banglish",
    body: "Typed messages and voice notes run through gemini-transcribe-1 and route across Gemini, DeepSeek, and a zero-cost deterministic local engine.",
  },
  {
    icon: Database,
    title: "Clean ingestion & quarantine",
    body: "Phone numbers normalize to E.164, dates to ISO-8601, exact duplicates drop, and suspicious rows like negative totals are quarantined for human review.",
  },
  {
    icon: Split,
    title: "Ordered, duplicate-proof events",
    body: "Per-conversation advisory locks deduplicate replayed webhooks and stop out-of-order stale messages from reversing newer customer instructions.",
  },
];

export default function LandingPage() {
  const [currency, setCurrency] = useState<"BDT" | "USD">("BDT");
  const [previewApproved, setPreviewApproved] = useState(false);

  return (
    <div className="min-h-screen bg-[var(--paper-bg)] text-[var(--paper-ink)]">
      {/* Quiet top navigation */}
      <header className="sticky top-0 z-20 border-b border-[var(--paper-border)] bg-[var(--paper-bg)]/95 backdrop-blur-sm safe-top">
        <div className="mx-auto flex min-h-16 max-w-[1200px] items-center justify-between gap-3 px-4 sm:px-6">
          <Link href="/" className="flex items-center gap-2 text-[16px] sm:text-[17px] font-semibold tracking-[-0.015em] shrink-0">
            <span className="h-2.5 w-2.5 rounded-full bg-[var(--accent)]" />
            <span>BhoroshaDesk</span>
          </Link>
          <nav aria-label="Landing sections" className="hidden md:flex items-center gap-8 text-[14px] font-medium text-[var(--paper-ink)]/85">
            <a href="#features" className="hover:text-[var(--paper-ink)] transition-colors">Features</a>
            <a href="#architecture" className="hover:text-[var(--paper-ink)] transition-colors">Safety</a>
            <a href="#pricing" className="hover:text-[var(--paper-ink)] transition-colors">Pricing</a>
          </nav>
          <div className="flex items-center gap-2 sm:gap-3 shrink-0">
            <ThemeToggle surface="paper" />
            <Link
              href="/login"
              className="hidden sm:inline-flex text-[14px] font-medium text-[var(--paper-ink)]/85 hover:text-[var(--paper-ink)] transition-colors"
            >
              Sign in
            </Link>
            <Link
              href="/login"
              className="inline-flex h-9 items-center rounded-[8px] bg-[var(--primary-btn-bg)] px-3.5 sm:px-4 text-[13.5px] sm:text-[14px] font-medium text-[var(--primary-btn-ink)] transition-colors hover:bg-[var(--primary-btn-hover)] whitespace-nowrap"
            >
              Open demo
            </Link>
          </div>
        </div>
      </header>

      {/* Split Editorial Hero with live coded Aurora ORD-2001 moment */}
      <section className="mx-auto max-w-[1200px] px-4 sm:px-6 py-12 sm:py-16 lg:py-24">
        <div className="grid grid-cols-1 items-center gap-10 lg:gap-12 lg:grid-cols-12">
          <div className="lg:col-span-6 enter-quiet">
            <p className="font-mono text-[13px] font-medium text-[var(--accent-text)]">
              Aurora · ByteKart · GreenLeaf
            </p>
            <h1 className="mt-4 text-[34px] font-medium leading-[1.08] tracking-[-0.03em] text-[var(--paper-ink)] sm:text-[52px] lg:text-[56px]">
              Order support that never leaks or double-refunds
            </h1>
            <p className="mt-6 max-w-[34rem] text-[18px] leading-[1.55] text-[var(--paper-secondary)]">
              Built for multi-brand retail groups in Bangladesh. Answer Bangla, English, and Banglish order messages safely under payment timeouts, duplicate webhooks, and provider outages.
            </p>
            <div className="mt-8 flex flex-wrap items-center gap-3">
              <Link
                href="/login"
                className="inline-flex h-11 items-center gap-2 rounded-[8px] bg-[var(--accent)] px-5 text-[14px] font-medium text-[var(--accent-ink)] transition-colors hover:bg-[var(--accent-hover)]"
              >
                Explore live console
                <ArrowRight className="h-4 w-4" strokeWidth={1.5} />
              </Link>
              <a
                href="#architecture"
                className="inline-flex h-11 items-center rounded-[8px] border border-[var(--paper-border)] bg-[var(--paper-card)] px-5 text-[14px] font-medium text-[var(--paper-ink)] transition-colors hover:bg-[var(--paper-raised)]"
              >
                How safety works
              </a>
            </div>
          </div>

          {/* The Bright Moment: Live coded Aurora ORD-2001 refund approval card */}
          <div className="lg:col-span-6 enter-quiet">
            <div className="rounded-[16px] border border-[var(--paper-border)] bg-[var(--paper-card)] p-6 shadow-[0_8px_24px_rgba(31,27,22,0.06)]">
              <div className="flex items-center justify-between border-b border-[var(--paper-border)] pb-4">
                <div>
                  <p className="text-[14px] font-medium text-[var(--paper-ink)]">Aurora Fashion · ORD-2001</p>
                  <p className="mt-0.5 font-mono text-[12px] text-[var(--paper-muted)] tabular-nums">
                    +8801711000001 · Jamdani saree · bKash
                  </p>
                </div>
                <span className="inline-flex items-center gap-1.5 font-mono text-[12px] text-[var(--paper-secondary)]">
                  <span
                    className={`h-2 w-2 rounded-full ${
                      previewApproved ? "bg-[var(--positive)]" : "bg-[var(--warning)]"
                    }`}
                  />
                  {previewApproved ? "Approved & queued" : "Pending approval"}
                </span>
              </div>

              <div className="mt-4 rounded-[10px] bg-[var(--paper-raised)] p-4">
                <p className="text-[12px] text-[var(--paper-muted)]">Customer message · Banglish · seq 1</p>
                <p className="mt-1.5 text-[15px] leading-6 text-[var(--paper-ink)]">
                  “Amar saree ta te ekta chhera ache, taka ferot chai. ORD-2001”
                </p>
              </div>

              <div className="mt-4 grid grid-cols-1 gap-3 sm:grid-cols-3 sm:gap-4 border-b border-[var(--paper-border)] pb-4">
                <div>
                  <p className="text-[12px] text-[var(--paper-muted)]">Refund amount</p>
                  <p className="mt-1 font-mono text-[18px] font-medium tabular-nums">BDT 6,800</p>
                </div>
                <div>
                  <p className="text-[12px] text-[var(--paper-muted)]">Auto limit</p>
                  <p className="mt-1 font-mono text-[18px] font-medium tabular-nums">BDT 2,000</p>
                </div>
                <div>
                  <p className="text-[12px] text-[var(--paper-muted)]">Vision check</p>
                  <p className="mt-1 font-mono text-[14px] font-semibold text-[var(--accent-text)]">Damage flagged</p>
                </div>
              </div>

              <div className="mt-4 flex flex-wrap items-center justify-between gap-3">
                <span className="inline-flex items-center rounded-[6px] border border-[var(--paper-border)] bg-[var(--paper-raised)] px-2.5 py-1 font-mono text-[12px] font-medium text-[var(--paper-secondary)] tabular-nums">
                  pol:aurora-v2 · idemp:9f3a1c · 42ms · $0.0004
                </span>
                <button
                  type="button"
                  onClick={() => setPreviewApproved((v) => !v)}
                  className="inline-flex h-9 items-center rounded-[8px] border border-[var(--paper-border)] bg-[var(--primary-btn-bg)] px-4 text-[13px] font-medium text-[var(--primary-btn-ink)] transition-colors hover:bg-[var(--primary-btn-hover)]"
                >
                  {previewApproved ? "Reset preview" : "Approve refund"}
                </button>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* Capabilities */}
      <section id="features" className="defer-section border-t border-[var(--paper-border)] bg-[var(--paper-card)]">
        <div className="mx-auto max-w-[1200px] px-4 sm:px-6 py-16 sm:py-20">
          <div className="max-w-[36rem]">
            <h2 className="text-[32px] font-medium leading-[1.15] tracking-[-0.02em]">
              Engineered for failure conditions, not demo days
            </h2>
            <p className="mt-3 text-[16px] text-[var(--paper-secondary)]">
              Every safeguard runs deterministically in PostgreSQL and Python behind the language model.
            </p>
          </div>
          <div className="mt-12 grid grid-cols-1 gap-6 md:grid-cols-2 lg:grid-cols-3">
            {CAPABILITIES.map((c) => {
              const Icon = c.icon;
              return (
                <div
                  key={c.title}
                  className="rounded-[12px] border border-[var(--paper-border)] bg-[var(--paper-bg)] p-6"
                >
                  <Icon className="h-5 w-5 text-[var(--accent-text)]" strokeWidth={1.75} />
                  <h3 className="mt-4 text-[16px] font-medium text-[var(--paper-ink)]">{c.title}</h3>
                  <p className="mt-2 text-[14px] leading-6 text-[var(--paper-secondary)]">{c.body}</p>
                </div>
              );
            })}
          </div>
        </div>
      </section>

      {/* Architecture / Proof Strip */}
      <section id="architecture" className="defer-section border-t border-[var(--paper-border)]">
        <div className="mx-auto max-w-[1200px] px-4 sm:px-6 py-16 sm:py-20">
          <div className="grid grid-cols-1 gap-8 lg:grid-cols-12">
            <div className="lg:col-span-5">
              <h2 className="text-[32px] font-medium leading-[1.15] tracking-[-0.02em]">
                Three layers between a prompt and your ledger
              </h2>
              <p className="mt-3 text-[15px] leading-6 text-[var(--paper-secondary)]">
                LLMs interpret intent and draft replies in the customer&apos;s language. They never write SQL, never bypass brand policy, and never move money directly.
              </p>
            </div>
            <div className="lg:col-span-7 divide-y divide-[var(--paper-border)] rounded-[12px] border border-[var(--paper-border)] bg-[var(--paper-card)]">
              {[
                ["01", "PostgreSQL RLS + SQL ownership", "Runtime role has NOBYPASSRLS; every lookup filters by tenant_id and verified E.164 phone."],
                ["02", "Deterministic policy guardrails", "Enforces ByteKart no-warranty-duration rule, Aurora sale windows, and BDT 2,000 approval gates."],
                ["03", "Transactional outbox + reconciliation", "Workers claim leases, reconcile GET /refunds after crashes, and send stable Idempotency-Keys."],
              ].map(([num, title, desc]) => (
                <div key={num} className="flex gap-5 p-5">
                  <span className="font-mono text-[13px] text-[var(--paper-muted)] tabular-nums">{num}</span>
                  <div>
                    <h3 className="text-[15px] font-medium text-[var(--paper-ink)]">{title}</h3>
                    <p className="mt-1 text-[14px] text-[var(--paper-secondary)]">{desc}</p>
                  </div>
                </div>
              ))}
            </div>
          </div>
        </div>
      </section>

      {/* Pricing */}
      <section id="pricing" className="defer-section border-t border-[var(--paper-border)] bg-[var(--paper-card)]">
        <div className="mx-auto max-w-[1200px] px-4 sm:px-6 py-16 sm:py-20">
          <div className="flex flex-wrap items-end justify-between gap-4">
            <div>
              <h2 className="text-[32px] font-medium leading-[1.15] tracking-[-0.02em]">
                Straightforward pricing per retail group
              </h2>
              <p className="mt-2 text-[15px] text-[var(--paper-secondary)]">
                Average AI inference stays under $0.005 per message with Gemini Flash and DeepSeek fallback.
              </p>
            </div>
            <div className="inline-flex rounded-[8px] border border-[var(--paper-border)] bg-[var(--paper-bg)] p-1">
              {(["BDT", "USD"] as const).map((c) => (
                <button
                  key={c}
                  type="button"
                  onClick={() => setCurrency(c)}
                  className={`rounded-[6px] px-3 py-1.5 font-mono text-[12px] transition-colors ${
                    currency === c
                      ? "bg-[var(--paper-card)] text-[var(--paper-ink)] shadow-[0_1px_2px_rgba(0,0,0,0.05)]"
                      : "text-[var(--paper-muted)] hover:text-[var(--paper-ink)]"
                  }`}
                >
                  {c}
                </button>
              ))}
            </div>
          </div>

          <div className="mt-10 grid grid-cols-1 gap-6 lg:grid-cols-3">
            {PLANS.map((plan) => (
              <div
                key={plan.code}
                className={`flex flex-col rounded-[14px] border p-6 ${
                  plan.highlighted
                    ? "border-[var(--accent)] bg-[var(--paper-bg)]"
                    : "border-[var(--paper-border)] bg-[var(--paper-bg)]"
                }`}
              >
                <div className="flex items-center justify-between">
                  <h3 className="text-[18px] font-medium">{plan.name}</h3>
                  {plan.highlighted && (
                    <span className="font-mono text-[12px] font-medium text-[var(--accent-text)]">Recommended</span>
                  )}
                </div>
                <p className="mt-2 text-[14px] text-[var(--paper-secondary)]">{plan.description}</p>
                <p className="mt-6 font-mono text-[32px] font-semibold leading-none tracking-[-0.02em] tabular-nums">
                  {currency === "BDT" ? `BDT ${plan.bdt.toLocaleString("en-US")}` : `$${plan.usd}`}
                  <span className="ml-1 font-sans text-[14px] font-normal text-[var(--paper-secondary)]">/ month</span>
                </p>
                <ul className="mt-6 space-y-2.5 flex-1">
                  {plan.features.map((f) => (
                    <li key={f} className="flex items-start gap-2.5 text-[14px] text-[var(--paper-secondary)]">
                      <Check className="mt-0.5 h-4 w-4 shrink-0 text-[var(--accent-text)]" strokeWidth={1.75} />
                      <span>{f}</span>
                    </li>
                  ))}
                </ul>
                <Link
                  href="/login"
                  className={`mt-8 inline-flex h-10 items-center justify-center rounded-[8px] text-[14px] font-medium transition-colors ${
                    plan.highlighted
                      ? "bg-[var(--accent)] text-[var(--accent-ink)] hover:bg-[var(--accent-hover)]"
                      : "border border-[var(--paper-border)] bg-[var(--paper-card)] text-[var(--paper-ink)] hover:bg-[var(--paper-raised)]"
                  }`}
                >
                  Start with {plan.name.split(" ")[0]}
                </Link>
              </div>
            ))}
          </div>
        </div>
      </section>

      <footer className="border-t border-[var(--paper-border)] py-8">
        <div className="mx-auto flex max-w-[1200px] flex-wrap items-center justify-between gap-4 px-6 text-[13px] text-[var(--paper-muted)]">
          <span>BhoroshaDesk · Multi-brand support & refund operations</span>
          <span className="font-mono text-[12px]">bhoroshadesk.musfiqdehan.com</span>
        </div>
      </footer>
    </div>
  );
}
