"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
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
import { useAuth } from "@/lib/auth";
import { cn } from "@/lib/utils";
import { ThemeToggle } from "@/components/ui/primitives";
import { SelectDropdown } from "@/components/ui/form-controls";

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
  const [mobileOpen, setMobileOpen] = useState(false);

  useEffect(() => {
    if (!auth.loading && !auth.user) {
      router.replace(`/login?next=${encodeURIComponent(pathname || "/app")}`);
    }
  }, [auth.loading, auth.user, pathname, router]);

  if (auth.loading || !auth.user) {
    return (
      <div className="min-h-screen bg-[var(--app-bg)] text-[var(--app-secondary)] flex items-center justify-center">
        <p className="font-mono text-[13px]">Checking session...</p>
      </div>
    );
  }

  if (mode === "platform" && !auth.user.is_platform_admin) {
    return (
      <div className="min-h-screen bg-[var(--app-bg)] text-[var(--app-ink)] flex items-center justify-center p-6">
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

  const navItems = mode === "platform" ? PLATFORM_NAV : TENANT_NAV.filter((n) => !n.permission || auth.hasPermission(n.permission));

  async function handleLogout() {
    await auth.logout();
    router.push("/login");
  }

  const sidebarContent = (
    <div className="flex h-full flex-col bg-[var(--app-sidebar)] p-4">
      <div className="flex items-center justify-between px-2 pb-4">
        <Link href="/" className="flex items-center gap-2 text-[16px] font-medium tracking-[-0.01em] text-[var(--app-ink)]">
          <span className="h-2 w-2 rounded-full bg-[var(--accent)]" />
          <span>BhoroshaDesk</span>
        </Link>
        <button
          type="button"
          className="lg:hidden rounded-[6px] p-1 text-[var(--app-secondary)]"
          onClick={() => setMobileOpen(false)}
        >
          <X className="h-4 w-4" strokeWidth={1.5} />
        </button>
      </div>

      {/* Mode / Brand switcher */}
      {auth.user?.is_platform_admin && (
        <div className="mb-4 flex gap-1 rounded-[8px] border border-[var(--app-border)] bg-[var(--app-card)] p-1">
          <Link
            href="/app"
            className={cn(
              "flex-1 rounded-[6px] px-2 py-1 text-center text-[12px] font-medium transition-colors duration-150",
              mode === "tenant"
                ? "bg-[var(--app-raised)] text-[var(--app-ink)]"
                : "text-[var(--app-muted)] hover:text-[var(--app-ink)]"
            )}
          >
            Brand desk
          </Link>
          <Link
            href="/platform"
            className={cn(
              "flex-1 rounded-[6px] px-2 py-1 text-center text-[12px] font-medium transition-colors duration-150",
              mode === "platform"
                ? "bg-[var(--app-raised)] text-[var(--app-ink)]"
                : "text-[var(--app-muted)] hover:text-[var(--app-ink)]"
            )}
          >
            Platform
          </Link>
        </div>
      )}

      {mode === "tenant" && auth.accessible_tenants.length > 0 && (
        <div className="mb-4 px-1">
          <label className="mb-1.5 block text-[12px] text-[var(--app-muted)]">Active brand</label>
          <SelectDropdown
            ariaLabel="Active brand"
            value={auth.activeTenantSlug}
            disabled={!auth.user?.is_platform_admin}
            onChange={(slug) => {
              auth.switchTenant(slug);
              router.refresh();
            }}
            options={auth.accessible_tenants.map((t) => ({
              value: t.slug,
              label: t.name,
            }))}
          />
        </div>
      )}

      <p className="mt-2 mb-2 px-2 text-[12px] text-[var(--app-muted)]">
        {mode === "platform" ? "Platform controls" : "Operations"}
      </p>
      <nav className="flex flex-1 flex-col gap-1 overflow-y-auto overscroll-contain pr-0.5">
        {navItems.map((item) => {
          const active = pathname === item.href;
          const Icon = item.icon;
          return (
            <Link
              key={item.href}
              href={item.href}
              onClick={() => setMobileOpen(false)}
              className={cn(
                "focus-ring flex h-9 shrink-0 items-center gap-2.5 rounded-[8px] px-2.5 text-[14px] transition-colors duration-150",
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

      <div className="mt-4 shrink-0 border-t border-[var(--app-border)] pt-4">
        <div className="flex items-center justify-between gap-2 px-1">
          <div className="min-w-0">
            <p className="truncate text-[13px] font-medium text-[var(--app-ink)]">
              {auth.user?.full_name || "Guest"}
            </p>
            <p className="truncate font-mono text-[12px] text-[var(--app-secondary)]">
              {auth.roles[0] || "viewer"}
            </p>
          </div>
          <div className="flex items-center gap-1.5">
            <ThemeToggle />
            <button
              type="button"
              onClick={handleLogout}
              aria-label="Sign out"
              className="focus-ring inline-flex h-9 w-9 items-center justify-center rounded-[8px] border border-[var(--app-border)] bg-[var(--app-card)] text-[var(--app-ink)] hover:bg-[var(--app-raised)]"
            >
              <LogOut className="h-4 w-4" strokeWidth={1.5} />
            </button>
          </div>
        </div>
      </div>
    </div>
  );

  return (
    <div className="min-h-screen bg-[var(--app-bg)] text-[var(--app-ink)] flex">
      {/* Desktop sidebar */}
      <aside className="hidden lg:block w-[248px] xl:w-[256px] shrink-0 border-r border-[var(--app-border)] sticky top-0 h-dvh">
        {sidebarContent}
      </aside>

      {/* Mobile drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div className="fixed inset-0 bg-black/40" onClick={() => setMobileOpen(false)} />
          <div className="relative z-10 w-[264px] max-w-[82vw] border-r border-[var(--app-border)]">
            {sidebarContent}
          </div>
        </div>
      )}

      <main className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-20 flex h-14 items-center justify-between gap-4 border-b border-[var(--app-border)] bg-[var(--app-bg)]/95 px-4 sm:px-6 lg:px-8 backdrop-blur-sm">
          <div className="flex items-center gap-3 min-w-0">
            <button
              type="button"
              onClick={() => setMobileOpen(true)}
              aria-label="Open navigation"
              className="lg:hidden rounded-[8px] border border-[var(--app-border)] p-1.5 text-[var(--app-secondary)]"
            >
              <Menu className="h-4 w-4" strokeWidth={1.5} />
            </button>
            <h1 className="shrink-0 truncate text-[16px] font-medium tracking-[-0.01em] text-[var(--app-ink)]">
              {title}
            </h1>
            {subtitle && (
              <>
                <span aria-hidden="true" className="hidden sm:inline h-3.5 w-px shrink-0 bg-[var(--app-border)]" />
                <span className="hidden sm:inline font-mono text-[12px] text-[var(--app-muted)] truncate">
                  {subtitle}
                </span>
              </>
            )}
          </div>
          <div className="flex shrink-0 items-center gap-2">
            <span className="hidden md:inline-flex items-center gap-2 font-mono text-[12px] font-medium text-[var(--app-secondary)]">
              <span className="h-2 w-2 rounded-full bg-[var(--positive)]" />
              RLS enforced
            </span>
          </div>
        </header>

        <div className="w-full flex-1 px-4 py-5 sm:px-6 sm:py-6 lg:px-8">{children}</div>
      </main>
    </div>
  );
}
