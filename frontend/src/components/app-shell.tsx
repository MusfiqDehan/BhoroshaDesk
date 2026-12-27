"use client";

import React, { useCallback, useEffect, useId, useRef, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useQueryClient } from "@tanstack/react-query";
import {
  Activity,
  Building2,
  CheckSquare,
  FileText,
  Inbox,
  Layers,
  LogOut,
  Menu,
  MessageSquare,
  Package,
  Shield,
  ShieldAlert,
  SlidersHorizontal,
  Users,
  X,
} from "lucide-react";
import { apiFetch } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { formatRole } from "@/lib/labels";
import { cn } from "@/lib/utils";
import { ThemeToggle } from "@/components/ui/primitives";
import { SelectDropdown } from "@/components/ui/form-controls";
import { BrandLogo } from "@/components/brand-logo";

interface NavItem {
  label: string;
  href: string;
  icon: React.ComponentType<{ className?: string; strokeWidth?: number }>;
  permission?: string;
}

const TENANT_NAV: NavItem[] = [
  { label: "Overview", href: "/app", icon: Activity, permission: "analytics.read" },
  { label: "Approvals", href: "/app/approvals", icon: CheckSquare, permission: "refunds.read" },
  { label: "Inbox", href: "/app/conversations", icon: Inbox, permission: "conversations.read" },
  { label: "Simulator", href: "/app/simulator", icon: MessageSquare, permission: "simulator.use" },
  { label: "Orders", href: "/app/orders", icon: Package, permission: "orders.read" },
  { label: "Policies", href: "/app/policies", icon: FileText, permission: "policies.read" },
  { label: "Branches", href: "/app/branches", icon: Building2, permission: "orders.read" },
  { label: "Team", href: "/app/team", icon: Users, permission: "team.manage" },
  { label: "Audit trail", href: "/app/audit", icon: Shield, permission: "audit.read" },
];

const PLATFORM_NAV: NavItem[] = [
  { label: "Platform overview", href: "/platform", icon: Activity },
  { label: "Brands & security", href: "/platform/tenants", icon: Building2 },
  { label: "Feature flags", href: "/platform/features", icon: SlidersHorizontal },
  { label: "RBAC matrix", href: "/platform/rbac", icon: Layers },
  { label: "Red-team runs", href: "/platform/red-team", icon: ShieldAlert },
  { label: "Global audit", href: "/platform/audit", icon: Shield },
];

export function AppShell({
  mode,
  title,
  subtitle,
  children,
}: {
  mode: "tenant" | "platform";
  title: string;
  subtitle?: string;
  children: React.ReactNode;
}) {
  const pathname = usePathname();
  const router = useRouter();
  const auth = useAuth();
  const qc = useQueryClient();
  const [mobileOpen, setMobileOpen] = useState(false);
  const [profileOpen, setProfileOpen] = useState(false);
  const drawerId = useId();
  const profilePopoverId = useId();
  const dialogRef = useRef<HTMLDialogElement>(null);
  const profileMenuRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!auth.loading && !auth.user) {
      router.replace(`/login?next=${encodeURIComponent(pathname || "/app")}`);
    }
  }, [auth.loading, auth.user, pathname, router]);

  // Sync native top-layer <dialog> for accessible mobile navigation drawer
  useEffect(() => {
    const dlg = dialogRef.current;
    if (!dlg) return;
    if (mobileOpen && !dlg.open) {
      if (typeof dlg.showModal === "function") dlg.showModal();
      else dlg.setAttribute("open", "");
    } else if (!mobileOpen && dlg.open) {
      if (typeof dlg.close === "function") dlg.close();
      else dlg.removeAttribute("open");
    }
  }, [mobileOpen]);

  // Close mobile profile popover on outside click or Escape
  useEffect(() => {
    if (!profileOpen) return;
    const onPointerDown = (e: MouseEvent) => {
      if (profileMenuRef.current && !profileMenuRef.current.contains(e.target as Node)) {
        setProfileOpen(false);
      }
    };
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") setProfileOpen(false);
    };
    document.addEventListener("mousedown", onPointerDown);
    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("mousedown", onPointerDown);
      document.removeEventListener("keydown", onKeyDown);
    };
  }, [profileOpen]);

  const prefetchRouteData = useCallback(
    (href: string) => {
      if (!auth.user) return;
      const slug = auth.activeTenantSlug;
      if (href === "/app") {
        void qc.prefetchQuery({
          queryKey: ["tenant-dashboard", slug],
          queryFn: () => apiFetch("/api/v1/tenants/current/dashboard"),
        });
      } else if (href === "/app/approvals") {
        void qc.prefetchQuery({
          queryKey: ["tenant-refunds", slug, "", "", "", null, "next"],
          queryFn: () => apiFetch("/api/v1/tenants/current/refunds?limit=10"),
        });
      } else if (href === "/app/orders") {
        void qc.prefetchQuery({
          queryKey: ["tenant-orders", slug, "", "", "", null, "next"],
          queryFn: () => apiFetch("/api/v1/tenants/current/orders?limit=10"),
        });
      } else if (href === "/app/policies") {
        void qc.prefetchQuery({
          queryKey: ["tenant-policies", slug, "all", "", null, "next"],
          queryFn: () => apiFetch("/api/v1/tenants/current/policies?limit=10&status=all"),
        });
      } else if (href === "/app/audit") {
        void qc.prefetchQuery({
          queryKey: ["tenant-audit", slug, "", "", "", null, "next"],
          queryFn: () => apiFetch("/api/v1/tenants/current/audit?limit=10"),
        });
      } else if (href === "/platform") {
        void qc.prefetchQuery({
          queryKey: ["platform-overview", "", "all", "", null, "next"],
          queryFn: () => apiFetch("/api/v1/platform/overview?limit=10&hmac=all"),
        });
      } else if (href === "/platform/tenants") {
        void qc.prefetchQuery({
          queryKey: ["platform-tenants", "", "all", "", null, "next"],
          queryFn: () => apiFetch("/api/v1/platform/tenants?limit=10&hmac=all"),
        });
      }
    },
    [auth.activeTenantSlug, auth.user, qc]
  );

  if (auth.loading || !auth.user) {
    return (
      <div className="min-h-dvh bg-[var(--app-bg)] text-[var(--app-secondary)] flex items-center justify-center">
        <p className="font-mono text-[13px]">Checking session...</p>
      </div>
    );
  }

  if (mode === "platform" && !auth.user.is_platform_admin) {
    return (
      <div className="min-h-dvh bg-[var(--app-bg)] text-[var(--app-ink)] flex items-center justify-center p-6">
        <div className="max-w-md w-full rounded-[14px] border border-[var(--app-border)] bg-[var(--app-card)] p-6 space-y-4">
          <h1 className="text-[18px] font-medium">Platform administrator access required</h1>
          <p className="text-[14px] text-[var(--app-secondary)]">
            Your account ({auth.user.email}) is scoped strictly to your brand workspace and cannot access cross-brand platform controls.
          </p>
          <Link
            href="/app"
            className="inline-flex h-9 items-center rounded-[8px] bg-[var(--accent)] px-4 text-[13px] font-medium text-[var(--accent-ink)] hover:bg-[var(--accent-hover)]"
          >
            Back to Brand Desk
          </Link>
        </div>
      </div>
    );
  }

  const navItems =
    mode === "platform"
      ? PLATFORM_NAV
      : TENANT_NAV.filter((n) => !n.permission || auth.hasPermission(n.permission));

  const fullName = auth.user?.full_name || "Guest";
  const primaryRole = formatRole(auth.roles[0]);
  const userInitials =
    fullName
      .split(/\s+/)
      .filter(Boolean)
      .slice(0, 2)
      .map((part) => part[0]?.toUpperCase() || "")
      .join("") || "U";

  async function handleLogout() {
    setProfileOpen(false);
    await auth.logout();
    qc.clear();
    router.push("/login");
  }

  const renderSidebar = (isMobile = false) => (
    <div className="flex h-full flex-col bg-[var(--app-sidebar)] p-4 safe-bottom">
      <div className="flex items-center justify-between px-2 pb-4">
        <Link
          href={auth.user?.is_platform_admin ? "/" : "/app"}
          onClick={() => setMobileOpen(false)}
          className="text-[16px] font-semibold tracking-[-0.01em] text-[var(--app-ink)]"
        >
          <BrandLogo size={24} />
        </Link>
        {isMobile && (
          <button
            type="button"
            aria-label="Close navigation menu"
            className="focus-ring inline-flex h-9 w-9 items-center justify-center rounded-[8px] border border-[var(--app-border)] bg-[var(--app-card)] text-[var(--app-secondary)] hover:text-[var(--app-ink)]"
            onClick={() => setMobileOpen(false)}
          >
            <X className="h-4 w-4" strokeWidth={1.75} aria-hidden="true" />
          </button>
        )}
      </div>

      {/* Mode / Brand switcher — strictly platform admin only */}
      {auth.user?.is_platform_admin && (
        <div className="mb-4 flex gap-1 rounded-[8px] border border-[var(--app-border)] bg-[var(--app-card)] p-1">
          <Link
            href="/app"
            onClick={() => setMobileOpen(false)}
            className={cn(
              "flex-1 rounded-[6px] px-2 py-1.5 text-center text-[12px] font-medium transition-colors duration-150",
              mode === "tenant"
                ? "bg-[var(--app-raised)] text-[var(--app-ink)]"
                : "text-[var(--app-muted)] hover:text-[var(--app-ink)]"
            )}
          >
            Brand desk
          </Link>
          <Link
            href="/platform"
            onClick={() => setMobileOpen(false)}
            className={cn(
              "flex-1 rounded-[6px] px-2 py-1.5 text-center text-[12px] font-medium transition-colors duration-150",
              mode === "platform"
                ? "bg-[var(--app-raised)] text-[var(--app-ink)]"
                : "text-[var(--app-muted)] hover:text-[var(--app-ink)]"
            )}
          >
            Platform
          </Link>
        </div>
      )}

      {mode === "tenant" && auth.user?.is_platform_admin && auth.accessible_tenants.length > 0 && (
        <div className="mb-4 px-1">
          <label className="mb-1.5 block text-[12px] text-[var(--app-muted)]">Active brand</label>
          <SelectDropdown
            ariaLabel="Active brand"
            value={auth.activeTenantSlug}
            onChange={(slug) => {
              auth.switchTenant(slug);
              void qc.invalidateQueries({ predicate: (q) => String(q.queryKey[0] || "").startsWith("tenant-") });
            }}
            options={auth.accessible_tenants.map((t) => ({
              value: t.slug,
              label: t.name,
            }))}
          />
        </div>
      )}

      {mode === "tenant" && !auth.user?.is_platform_admin && auth.tenant && (
        <div className="mb-4 min-w-0 rounded-[8px] border border-[var(--app-border)] bg-[var(--app-card)] px-3 py-2">
          <div className="truncate text-[13px] font-medium text-[var(--app-ink)]" title={auth.tenant.name}>
            {auth.tenant.name}
          </div>
          <div className="truncate font-mono text-[11px] text-[var(--app-muted)]" title={auth.tenant.subdomain}>
            {auth.tenant.subdomain}
          </div>
        </div>
      )}

      <p className="mt-2 mb-2 px-2 text-[12px] text-[var(--app-muted)]">
        {mode === "platform" ? "Platform controls" : "Operations"}
      </p>
      <nav aria-label={mode === "platform" ? "Platform navigation" : "Brand workspace navigation"} className="flex flex-1 flex-col gap-1 overflow-y-auto overscroll-contain pr-0.5">
        {navItems.map((item) => {
          const active = pathname === item.href;
          const Icon = item.icon;
          return (
            <Link
              key={item.href}
              href={item.href}
              aria-current={active ? "page" : undefined}
              onMouseEnter={() => prefetchRouteData(item.href)}
              onFocus={() => prefetchRouteData(item.href)}
              onClick={() => setMobileOpen(false)}
              className={cn(
                "focus-ring flex min-h-9 shrink-0 items-center gap-2.5 rounded-[8px] px-2.5 py-1.5 text-[14px] transition-colors duration-150",
                active
                  ? "bg-[var(--app-card)] font-medium text-[var(--app-ink)] shadow-[0_1px_2px_rgba(0,0,0,0.04)] border border-[var(--app-border)]"
                  : "text-[var(--app-secondary)] hover:bg-[var(--app-raised)] hover:text-[var(--app-ink)] border border-transparent"
              )}
            >
              <Icon className="h-4 w-4 shrink-0 text-[var(--app-muted)]" strokeWidth={1.5} />
              <span className="truncate">{item.label}</span>
            </Link>
          );
        })}
      </nav>
    </div>
  );

  return (
    <div className="min-h-dvh bg-[var(--app-bg)] text-[var(--app-ink)] flex">
      {/* Desktop sidebar */}
      <aside className="hidden lg:block w-[248px] xl:w-[256px] shrink-0 border-r border-[var(--app-border)] sticky top-0 h-dvh">
        {renderSidebar(false)}
      </aside>

      {/* Native top-layer modal <dialog> for mobile navigation drawer */}
      <dialog
        ref={dialogRef}
        id={drawerId}
        aria-label="Navigation drawer"
        onClose={() => setMobileOpen(false)}
        onClick={(e) => {
          if (e.target === dialogRef.current) setMobileOpen(false);
        }}
        className="lg:hidden m-0 h-dvh max-h-dvh w-[min(280px,84vw)] max-w-[84vw] border-0 border-r border-[var(--app-border)] bg-transparent p-0 text-[var(--app-ink)]"
      >
        {mobileOpen ? renderSidebar(true) : null}
      </dialog>

      <main className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-20 flex min-h-14 items-center justify-between gap-2 sm:gap-3 border-b border-[var(--app-border)] bg-[var(--app-bg)]/95 px-3 sm:px-6 lg:px-8 backdrop-blur-sm safe-top">
          <div className="flex items-center gap-2 sm:gap-3 min-w-0 flex-1">
            <button
              type="button"
              onClick={() => setMobileOpen(true)}
              aria-label="Open navigation"
              aria-expanded={mobileOpen}
              aria-controls={drawerId}
              className="focus-ring lg:hidden inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-[8px] border border-[var(--app-border)] bg-[var(--app-card)] text-[var(--app-secondary)] hover:text-[var(--app-ink)]"
            >
              <Menu className="h-4 w-4" strokeWidth={1.75} aria-hidden="true" />
            </button>
            <div className="min-w-0 flex items-center gap-3">
              <h1 className="truncate text-[15px] sm:text-[16px] font-medium tracking-[-0.01em] text-[var(--app-ink)]">
                {title}
              </h1>
              {subtitle && (
                <>
                  <span aria-hidden="true" className="hidden xl:inline h-3.5 w-px shrink-0 bg-[var(--app-border)]" />
                  <span className="hidden xl:inline font-mono text-[12px] text-[var(--app-muted)] truncate max-w-[320px]">
                    {subtitle}
                  </span>
                </>
              )}
            </div>
          </div>

          <div className="flex shrink-0 items-center gap-1.5 sm:gap-2.5">
            {/* User profile & role: inline on sm+, compact expandable avatar button on mobile */}
            <div ref={profileMenuRef} className="relative">
              <button
                type="button"
                onClick={() => setProfileOpen((v) => !v)}
                aria-label={`Account: ${fullName} (${primaryRole})`}
                aria-expanded={profileOpen}
                aria-controls={profilePopoverId}
                title={`${fullName} (${auth.user?.email || ""}) · ${primaryRole}`}
                className="focus-ring flex items-center gap-2.5 rounded-[9px] border border-transparent sm:border-[var(--app-border)] sm:bg-[var(--app-card)] p-0.5 sm:py-1 sm:pl-1.5 sm:pr-3 text-left transition-colors hover:bg-[var(--app-raised)] sm:hover:bg-[var(--app-raised)]"
              >
                <span
                  aria-hidden="true"
                  className="inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-[7px] border border-[var(--app-border)] sm:border-transparent bg-[var(--accent-soft)] font-mono text-[12px] font-semibold text-[var(--accent-text)]"
                >
                  {userInitials}
                </span>
                <div className="hidden sm:block min-w-0 max-w-[150px] md:max-w-[190px]">
                  <div className="truncate text-[13px] font-medium leading-tight text-[var(--app-ink)]">
                    {fullName}
                  </div>
                  <div className="truncate font-mono text-[11px] leading-tight text-[var(--app-muted)]">
                    {primaryRole}
                  </div>
                </div>
              </button>

              {profileOpen && (
                <div
                  id={profilePopoverId}
                  role="region"
                  aria-label="User profile details"
                  className="absolute right-0 top-full mt-2 w-60 max-w-[calc(100vw-2rem)] rounded-[10px] border border-[var(--app-border)] bg-[var(--app-card)] p-3 shadow-[0_10px_28px_rgba(0,0,0,0.16)]"
                >
                  <div className="flex items-center gap-2.5">
                    <span
                      aria-hidden="true"
                      className="inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-[8px] bg-[var(--accent-soft)] font-mono text-[12.5px] font-semibold text-[var(--accent-text)]"
                    >
                      {userInitials}
                    </span>
                    <div className="min-w-0 flex-1">
                      <div className="truncate text-[13.5px] font-medium text-[var(--app-ink)]">{fullName}</div>
                      <div className="truncate font-mono text-[11.5px] text-[var(--accent-text)]">{primaryRole}</div>
                    </div>
                  </div>
                  {auth.user?.email && (
                    <div className="mt-2.5 truncate border-t border-[var(--app-border)] pt-2 font-mono text-[11.5px] text-[var(--app-muted)]">
                      {auth.user.email}
                    </div>
                  )}
                </div>
              )}
            </div>

            <span aria-hidden="true" className="hidden sm:inline h-5 w-px shrink-0 bg-[var(--app-border)]" />

            <ThemeToggle />
            <button
              type="button"
              onClick={handleLogout}
              aria-label="Sign out"
              title="Sign out"
              className="focus-ring inline-flex h-9 w-9 items-center justify-center rounded-[8px] border border-[var(--app-border)] bg-[var(--app-card)] text-[var(--app-ink)] transition-colors hover:bg-[var(--app-raised)]"
            >
              <LogOut className="h-4 w-4" strokeWidth={1.6} aria-hidden="true" />
            </button>
          </div>
        </header>

        <div className="w-full flex-1 px-4 py-5 sm:px-6 sm:py-6 lg:px-8 safe-bottom">{children}</div>
      </main>
    </div>
  );
}
