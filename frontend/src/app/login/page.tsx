"use client";

import React, { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { toast } from "sonner";
import { apiFetch, setAuthTokens } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { PasswordInput } from "@/components/ui/form-controls";
import { ThemeToggle } from "@/components/ui/primitives";

const DEMO_ACCOUNTS = [
  { label: "Platform Admin", email: "admin@bhoroshadesk.com", pass: "Bhorosha@2026!", scope: "All brands · feature flags · RBAC", dest: "/platform" },
  { label: "Aurora Brand Admin", email: "aurora@bhoroshadesk.com", pass: "Aurora@2026!", scope: "Aurora · approvals · policies · branches", dest: "/app" },
  { label: "ByteKart Approver", email: "bytekart@bhoroshadesk.com", pass: "ByteKart@2026!", scope: "ByteKart · approve refunds > BDT 2,000", dest: "/app/approvals" },
  { label: "GreenLeaf Agent", email: "greenleaf@bhoroshadesk.com", pass: "GreenLeaf@2026!", scope: "GreenLeaf · lookups · simulator", dest: "/app/simulator" },
];

export default function LoginPage() {
  const router = useRouter();
  const auth = useAuth();
  const [email, setEmail] = useState("admin@bhoroshadesk.com");
  const [password, setPassword] = useState("Bhorosha@2026!");
  const [submitting, setSubmitting] = useState(false);

  async function doLogin(eMail: string, pwd: string, target?: string) {
    setSubmitting(true);
    try {
      const res = await apiFetch<{ data: any }>("/api/v1/auth/login", {
        method: "POST",
        body: JSON.stringify({ email: eMail, password: pwd }),
      });
      setAuthTokens({
        access_token: res.data.access_token,
        refresh_token: res.data.refresh_token,
        expires_in: res.data.expires_in,
      });
      // Hydrate directly from login response (skips redundant /auth/me round-trip)
      auth.hydrateFromSession(res.data);
      toast.success(`Signed in as ${res.data.user.full_name}`);
      const nextParam =
        typeof window !== "undefined" ? new URLSearchParams(window.location.search).get("next") : null;
      const safeNext =
        nextParam && (nextParam.startsWith("/app") || nextParam.startsWith("/platform")) && !nextParam.startsWith("//")
          ? nextParam
          : null;
      if (target) {
        router.push(target);
      } else if (safeNext) {
        router.push(safeNext);
      } else if (res.data.user.is_platform_admin) {
        router.push("/platform");
      } else {
        router.push("/app");
      }
    } catch (err: any) {
      toast.error(err.message || "Sign in failed");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="min-h-screen bg-[var(--paper-bg)] text-[var(--paper-ink)] flex flex-col">
      <header className="mx-auto flex h-16 w-full max-w-[1100px] items-center justify-between px-6">
        <Link href="/" className="flex items-center gap-2 text-[16px] font-semibold">
          <span className="h-2.5 w-2.5 rounded-full bg-[var(--accent)]" />
          <span>BhoroshaDesk</span>
        </Link>
        <div className="flex items-center gap-3">
          <ThemeToggle surface="paper" />
          <Link href="/" className="text-[14px] font-medium text-[var(--paper-secondary)] hover:text-[var(--paper-ink)]">
            Back to overview
          </Link>
        </div>
      </header>

      <div className="mx-auto flex flex-1 w-full max-w-[920px] items-center px-6 py-12">
        <div className="grid w-full grid-cols-1 gap-8 md:grid-cols-12">
          <form
            onSubmit={(e) => {
              e.preventDefault();
              doLogin(email, password);
            }}
            className="md:col-span-6 rounded-[14px] border border-[var(--paper-border)] bg-[var(--paper-card)] p-6"
          >
            <h1 className="text-[24px] font-medium tracking-[-0.02em]">Sign in</h1>
            <p className="mt-1 text-[14px] text-[var(--paper-secondary)]">
              Access your brand workspace or platform admin controls.
            </p>

            <div className="mt-6 space-y-4">
              <div>
                <label className="mb-1.5 block text-[13px] text-[var(--paper-secondary)]">Email</label>
                <input
                  type="email"
                  required
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  className="focus-ring h-10 w-full rounded-[8px] border border-[var(--paper-border)] bg-[var(--paper-bg)] px-3 text-[14px] text-[var(--paper-ink)]"
                />
              </div>
              <div>
                <label className="mb-1.5 block text-[13px] font-medium text-[var(--paper-secondary)]">Password</label>
                <PasswordInput
                  surface="paper"
                  required
                  autoComplete="current-password"
                  value={password}
                  onChange={setPassword}
                />
              </div>
              <button
                type="submit"
                disabled={submitting}
                className="inline-flex h-10 w-full items-center justify-center rounded-[8px] bg-[var(--accent)] text-[14px] font-medium text-[var(--accent-ink)] transition-colors hover:bg-[var(--accent-hover)] disabled:opacity-60"
              >
                {submitting ? "Signing in..." : "Sign in"}
              </button>
            </div>
          </form>

          <div className="md:col-span-6 rounded-[14px] border border-[var(--paper-border)] bg-[var(--paper-card)] p-6">
            <h2 className="text-[16px] font-medium">Demo roles</h2>
            <p className="mt-1 text-[13px] text-[var(--paper-secondary)]">
              Seeded accounts for testing RBAC and PostgreSQL tenant isolation.
            </p>
            <div className="mt-4 space-y-2.5">
              {DEMO_ACCOUNTS.map((acc) => (
                <button
                  key={acc.email}
                  type="button"
                  disabled={submitting}
                  onClick={() => {
                    setEmail(acc.email);
                    setPassword(acc.pass);
                    doLogin(acc.email, acc.pass, acc.dest);
                  }}
                  className="focus-ring flex w-full items-center justify-between rounded-[10px] border border-[var(--paper-border)] bg-[var(--paper-bg)] px-4 py-3 text-left transition-colors hover:bg-[var(--paper-raised)]"
                >
                  <div>
                    <p className="text-[14px] font-medium text-[var(--paper-ink)]">{acc.label}</p>
                    <p className="text-[12px] text-[var(--paper-secondary)]">{acc.scope}</p>
                  </div>
                  <span className="font-mono text-[12px] font-medium text-[var(--accent-text)]">Enter</span>
                </button>
              ))}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
