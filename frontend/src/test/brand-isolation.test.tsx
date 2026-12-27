import React from "react";
import { render, screen, within } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { describe, expect, it, vi } from "vitest";
import { extractSubdomainSlug } from "@/lib/subdomain";
import { AppShell } from "@/components/app-shell";

const mockAuthState = {
  loading: false,
  user: {
    id: "u-1",
    email: "aurora@bhoroshadesk.com",
    full_name: "Aurora Admin",
    is_platform_user: false,
    is_platform_admin: false,
    tenant_id: "t-aurora",
    branch_ids: [],
  },
  roles: ["brand_admin"],
  permissions: ["analytics.read", "simulator.use"],
  tenant: {
    id: "t-aurora",
    slug: "aurora",
    name: "Aurora Fashion",
    subdomain: "aurora.bhoroshadesk.musfiqdehan.com",
    auto_refund_limit_bdt: 2000,
  },
  accessible_tenants: [
    { id: "t-aurora", slug: "aurora", name: "Aurora Fashion", subdomain: "aurora.bhoroshadesk.musfiqdehan.com" },
  ],
  activeTenantSlug: "aurora",
  features: {},
  hasPermission: () => true,
  hasFeature: () => true,
  switchTenant: vi.fn(),
  hydrateFromSession: vi.fn(),
  refresh: vi.fn(),
  logout: vi.fn(),
};

vi.mock("next/navigation", () => ({
  usePathname: () => "/app",
  useRouter: () => ({ replace: vi.fn(), push: vi.fn() }),
}));

vi.mock("next-themes", () => ({
  useTheme: () => ({ resolvedTheme: "light", setTheme: vi.fn() }),
}));

vi.mock("@/lib/auth", () => ({
  useAuth: () => mockAuthState,
}));

describe("Subdomain extraction", () => {
  it("extracts brand slug from production sub-subdomains and localhost subdomains", () => {
    expect(extractSubdomainSlug("aurora.bhoroshadesk.musfiqdehan.com")).toBe("aurora");
    expect(extractSubdomainSlug("bytekart.localhost:3005")).toBe("bytekart");
    expect(extractSubdomainSlug("greenleaf.bhoroshadesk.musfiqdehan.com:443")).toBe("greenleaf");
  });

  it("returns null for apex domains and reserved prefixes", () => {
    expect(extractSubdomainSlug("bhoroshadesk.musfiqdehan.com")).toBeNull();
    expect(extractSubdomainSlug("localhost:3005")).toBeNull();
    expect(extractSubdomainSlug("127.0.0.1:3005")).toBeNull();
    expect(extractSubdomainSlug("www.bhoroshadesk.musfiqdehan.com")).toBeNull();
    expect(extractSubdomainSlug("api.bhoroshadesk.musfiqdehan.com")).toBeNull();
  });
});

describe("AppShell isolation and branding", () => {
  it("hides RLS badge and brand dropdown for regular brand users, and renders BrandLogo", () => {
    const qc = new QueryClient();
    const { container } = render(
      <QueryClientProvider client={qc}>
        <AppShell mode="tenant" title="Aurora Fashion">
          <div>Workspace body</div>
        </AppShell>
      </QueryClientProvider>
    );

    expect(screen.queryByText(/RLS enforced/i)).not.toBeInTheDocument();
    expect(screen.queryByRole("combobox", { name: "Active brand" })).not.toBeInTheDocument();
    expect(screen.queryByText("Platform")).not.toBeInTheDocument();
    expect(container.querySelector('img[src="/brand-logo.png"]')).toBeInTheDocument();

    // Profile, role, theme toggle, and sign-out live in the top header bar, not in the sidebar
    const header = container.querySelector("header") as HTMLElement;
    const aside = container.querySelector("aside") as HTMLElement;
    expect(within(header).getByText("Aurora Admin")).toBeInTheDocument();
    expect(within(header).getByText("Brand Admin")).toBeInTheDocument();
    expect(within(header).queryByText("brand_admin")).not.toBeInTheDocument();
    expect(within(header).getByRole("button", { name: "Toggle light and dark theme" })).toBeInTheDocument();
    expect(within(header).getByRole("button", { name: "Sign out" })).toBeInTheDocument();
    expect(within(aside).queryByRole("button", { name: "Sign out" })).not.toBeInTheDocument();
    expect(within(aside).queryByRole("button", { name: "Toggle light and dark theme" })).not.toBeInTheDocument();
  });

  it("shows brand switcher dropdown and platform toggle only for platform admins, without RLS badge", () => {
    const originalUser = mockAuthState.user;
    const originalTenants = mockAuthState.accessible_tenants;
    mockAuthState.user = {
      ...originalUser,
      email: "admin@bhoroshadesk.com",
      full_name: "Platform Admin",
      is_platform_user: true,
      is_platform_admin: true,
      tenant_id: null as any,
    };
    mockAuthState.accessible_tenants = [
      { id: "t-aurora", slug: "aurora", name: "Aurora Fashion", subdomain: "aurora.bhoroshadesk.musfiqdehan.com" },
      { id: "t-bytekart", slug: "bytekart", name: "ByteKart Electronics", subdomain: "bytekart.bhoroshadesk.musfiqdehan.com" },
    ];

    const qc = new QueryClient();
    try {
      render(
        <QueryClientProvider client={qc}>
          <AppShell mode="tenant" title="Brand desk">
            <div>Admin body</div>
          </AppShell>
        </QueryClientProvider>
      );

      expect(screen.queryByText(/RLS enforced/i)).not.toBeInTheDocument();
      expect(screen.getByRole("combobox", { name: "Active brand" })).toBeInTheDocument();
      expect(screen.getByText("Platform")).toBeInTheDocument();
    } finally {
      mockAuthState.user = originalUser;
      mockAuthState.accessible_tenants = originalTenants;
    }
  });
});
