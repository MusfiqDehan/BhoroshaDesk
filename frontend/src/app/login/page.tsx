"use client";

import React, { useEffect, useMemo, useState, useSyncExternalStore } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { toast } from "sonner";
import { apiFetch, setAuthTokens } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { getBrowserSubdomainSlug } from "@/lib/subdomain";
import { BrandLogo } from "@/components/brand-logo";
import { PasswordInput } from "@/components/ui/form-controls";
import { ThemeToggle } from "@/components/ui/primitives";

interface DemoAccount {
  label: string;
  email: string;
  pass: string;
  scope: string;
  dest: string;
  tenantSlug: string | null;
}

const DEMO_ACCOUNTS: DemoAccount[] = [
  {
    label: "Platform Admin",
    email: "admin@bhoroshadesk.com",
    pass: "Bhorosha@2026!",
    scope: "All brands · feature flags · RBAC",
    dest: "/platform",
    tenantSlug: null,
  },
  {
    label: "Aurora Brand Admin",
    email: "aurora@bhoroshadesk.com",
    pass: "Aurora@2026!",
    scope: "Aurora · approvals · policies · branches",
    dest: "/app",
    tenantSlug: "aurora",
  },
  {
    label: "ByteKart Approver",
    email: "bytekart@bhoroshadesk.com",
    pass: "ByteKart@2026!",
    scope: "ByteKart · approve refunds > BDT 2,000",
    dest: "/app/approvals",
    tenantSlug: "bytekart",
  },
  {
    label: "GreenLeaf Agent",
    email: "greenleaf@bhoroshadesk.com",
    pass: "GreenLeaf@2026!",
    scope: "GreenLeaf · lookups · simulator",
    dest: "/app/simulator",
    tenantSlug: "greenleaf",
  },
];

interface TenantContextData {
  is_brand_subdomain: boolean;
  requested_slug: string | null;
  exists: boolean;
  tenant: {
    slug: string;
    name: string;
    subdomain: string;
    status: string;
  } | null;
}

const noopSubscribe = () => () => {};
const getServerSubdomain = () => null;

export default function LoginPage() {
  const router = useRouter();
  const auth = useAuth();
  const subdomainSlug = useSyncExternalStore(noopSubscribe, getBrowserSubdomainSlug, getServerSubdomain);
  const [tenantCtx, setTenantCtx] = useState<TenantContextData | null>(null);
  const [emailDraft, setEmailDraft] = useState<string | null>(null);
  const [passwordDraft, setPasswordDraft] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    if (!subdomainSlug) return;
    let cancelled = false;
    void apiFetch<{ data: TenantContextData }>("/api/v1/auth/tenant-context")
      .then((res) => {
        if (!cancelled) setTenantCtx(res.data);
      })
      .catch(() => {
        if (!cancelled) {
          setTenantCtx({ is_brand_subdomain: true, requested_slug: subdomainSlug, exists: false, tenant: null });
        }
      });
    return () => {
      cancelled = true;
    };
  }, [subdomainSlug]);

  const isBrandSubdomain = Boolean(subdomainSlug);
  const ctxResolvedForSub =
    !isBrandSubdomain || (tenantCtx !== null && tenantCtx.requested_slug === subdomainSlug);
  const ctxLoading = isBrandSubdomain && !ctxResolvedForSub;
  const brandNotFound = isBrandSubdomain && ctxResolvedForSub && !tenantCtx?.exists;
  const brandTenant = isBrandSubdomain && tenantCtx?.requested_slug === subdomainSlug ? tenantCtx.tenant : null;

  const visibleDemoAccounts = useMemo(() => {
    if (!isBrandSubdomain) return DEMO_ACCOUNTS;
    if (!ctxResolvedForSub || !tenantCtx?.exists) return [];
    return DEMO_ACCOUNTS.filter((acc) => acc.tenantSlug === subdomainSlug);
  }, [ctxResolvedForSub, isBrandSubdomain, subdomainSlug, tenantCtx?.exists]);

  const defaultDemo = useMemo(() => {
    if (!isBrandSubdomain) return DEMO_ACCOUNTS[0];
    if (ctxResolvedForSub && tenantCtx?.exists) {
      return DEMO_ACCOUNTS.find((a) => a.tenantSlug === subdomainSlug) ?? null;
    }
    return null;
  }, [ctxResolvedForSub, isBrandSubdomain, subdomainSlug, tenantCtx?.exists]);

  const email = emailDraft ?? defaultDemo?.email ?? "";
  const password = passwordDraft ?? defaultDemo?.pass ?? "";

  async function doLogin(eMail: string, pwd: string, target?: string) {
    if (brandNotFound) {
      toast.error("Unknown brand workspace.");
      return;
    }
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
        nextParam &&
        (nextParam.startsWith("/app") || (!isBrandSubdomain && nextParam.startsWith("/platform"))) &&
        !nextParam.startsWith("//")
          ? nextParam
          : null;
      if (target) {
        router.push(target);
      } else if (safeNext) {
        router.push(safeNext);
      } else if (res.data.user.is_platform_admin && !isBrandSubdomain) {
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
        <Link href={isBrandSubdomain ? "/login" : "/"} className="text-[16px] font-semibold tracking-[-0.015em]">
          <BrandLogo size={26} label={brandTenant ? brandTenant.name : "BhoroshaDesk"} />
        </Link>
        <div className="flex items-center gap-3">
          <ThemeToggle surface="paper" />
          {!isBrandSubdomain && (
            <Link href="/" className="text-[14px] font-medium text-[var(--paper-secondary)] hover:text-[var(--paper-ink)]">
              Back to overview
            </Link>
          )}
        </div>
      </header>

      <div className="mx-auto flex flex-1 w-full max-w-[920px] items-center px-6 py-12">
        {brandNotFound ? (
          <div className="mx-auto w-full max-w-[460px] rounded-[14px] border border-[var(--paper-border)] bg-[var(--paper-card)] p-6 space-y-3">
            <h1 className="text-[22px] font-medium tracking-[-0.02em]">Workspace not found</h1>
            <p className="text-[14px] text-[var(--paper-secondary)]">
              No active brand workspace exists for <span className="font-mono text-[var(--paper-ink)]">{subdomainSlug}</span>.
              Check the workspace address or sign in from your brand&apos;s assigned domain.
            </p>
          </div>
        ) : (
          <div
            className={
              visibleDemoAccounts.length > 0
                ? "grid w-full grid-cols-1 gap-8 md:grid-cols-12"
                : "mx-auto w-full max-w-[460px]"
            }
          >
            <form
              onSubmit={(e) => {
                e.preventDefault();
                doLogin(email, password);
              }}
              className={
                visibleDemoAccounts.length > 0
                  ? "md:col-span-6 rounded-[14px] border border-[var(--paper-border)] bg-[var(--paper-card)] p-6"
                  : "rounded-[14px] border border-[var(--paper-border)] bg-[var(--paper-card)] p-6"
              }
            >
              <h1 className="text-[24px] font-medium tracking-[-0.02em]">
                {brandTenant ? `Sign in to ${brandTenant.name}` : "Sign in"}
              </h1>
              <p className="mt-1 text-[14px] text-[var(--paper-secondary)]">
                {brandTenant
                  ? `Restricted to ${brandTenant.name} team members.`
                  : "Access your brand workspace or platform admin controls."}
              </p>

              <div className="mt-6 space-y-4">
                <div>
                  <label className="mb-1.5 block text-[13px] text-[var(--paper-secondary)]">Email</label>
                  <input
                    type="email"
                    required
                    value={email}
                    onChange={(e) => setEmailDraft(e.target.value)}
                    placeholder={brandTenant ? `you@${brandTenant.slug}.com` : "you@company.com"}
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
                    onChange={setPasswordDraft}
                  />
                </div>
                <button
                  type="submit"
                  disabled={submitting || ctxLoading}
                  className="inline-flex h-10 w-full items-center justify-center rounded-[8px] bg-[var(--accent)] text-[14px] font-medium text-[var(--accent-ink)] transition-colors hover:bg-[var(--accent-hover)] disabled:opacity-60"
                >
                  {submitting ? "Signing in..." : "Sign in"}
                </button>
              </div>
            </form>

            {visibleDemoAccounts.length > 0 && (
              <div className="md:col-span-6 rounded-[14px] border border-[var(--paper-border)] bg-[var(--paper-card)] p-6">
                <h2 className="text-[16px] font-medium">
                  {brandTenant ? `${brandTenant.name} demo account` : "Demo roles"}
                </h2>
                <p className="mt-1 text-[13px] text-[var(--paper-secondary)]">
                  {brandTenant
                    ? `Seeded account scoped strictly to ${brandTenant.name}.`
                    : "Seeded accounts for testing brand workspaces and platform roles."}
                </p>
                <div className="mt-4 space-y-2.5">
                  {visibleDemoAccounts.map((acc) => (
                    <button
                      key={acc.email}
                      type="button"
                      disabled={submitting}
                      onClick={() => {
                        setEmailDraft(acc.email);
                        setPasswordDraft(acc.pass);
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
            )}
          </div>
        )}
      </div>
    </div>
  );
}
