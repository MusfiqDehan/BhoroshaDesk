"use client";

import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { AppShell } from "@/components/app-shell";
import { StatusDot } from "@/components/ui/primitives";
import { apiFetch } from "@/lib/api";
import { useAuth } from "@/lib/auth";

export default function BranchesPage() {
  const auth = useAuth();
  const qc = useQueryClient();
  const [code, setCode] = useState("");
  const [name, setName] = useState("");
  const [city, setCity] = useState("Dhaka");
  const [address, setAddress] = useState("");

  const { data } = useQuery({
    queryKey: ["tenant-branches", auth.activeTenantSlug],
    queryFn: () => apiFetch<{ data: any[] }>("/api/v1/tenants/current/branches"),
    enabled: !auth.loading && Boolean(auth.user),
  });

  const createMut = useMutation({
    mutationFn: () =>
      apiFetch("/api/v1/tenants/current/branches", {
        method: "POST",
        body: JSON.stringify({ code, name, city, address }),
      }),
    onSuccess: () => {
      toast.success("Branch added");
      setCode("");
      setName("");
      setAddress("");
      qc.invalidateQueries({ queryKey: ["tenant-branches"] });
    },
    onError: (err: any) => toast.error(err.message),
  });

  const branches = data?.data || [];

  return (
    <AppShell mode="tenant" title="Branches" subtitle="Physical hubs scoped under this brand">
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        <div className="lg:col-span-7 grid grid-cols-1 gap-4 sm:grid-cols-2 h-fit">
          {branches.map((b: any) => (
            <div key={b.id} className="rounded-[12px] border border-[var(--app-border)] bg-[var(--app-card)] p-5">
              <div className="flex items-center justify-between">
                <span className="font-mono text-[12px] text-[var(--app-muted)]">{b.code}</span>
                <StatusDot tone={b.is_active ? "positive" : "neutral"} label={b.is_default ? "Default hub" : "Active"} />
              </div>
              <h3 className="mt-2 text-[15px] font-medium">{b.name}</h3>
              <p className="mt-1 text-[13px] text-[var(--app-secondary)]">{b.address || b.city}</p>
            </div>
          ))}
        </div>

        {auth.hasPermission("branches.manage") && (
          <form
            onSubmit={(e) => {
              e.preventDefault();
              createMut.mutate();
            }}
            className="lg:col-span-5 h-fit rounded-[12px] border border-[var(--app-border)] bg-[var(--app-card)] p-5 space-y-4"
          >
            <h2 className="text-[15px] font-medium">Add branch hub</h2>
            <input
              required
              placeholder="Code (e.g. AUR-UTT)"
              value={code}
              onChange={(e) => setCode(e.target.value)}
              className="focus-ring h-9 w-full rounded-[8px] border border-[var(--app-border)] bg-[var(--app-bg)] px-3 font-mono text-[13px]"
            />
            <input
              required
              placeholder="Branch name"
              value={name}
              onChange={(e) => setName(e.target.value)}
              className="focus-ring h-9 w-full rounded-[8px] border border-[var(--app-border)] bg-[var(--app-bg)] px-3 text-[13px]"
            />
            <input
              placeholder="City"
              value={city}
              onChange={(e) => setCity(e.target.value)}
              className="focus-ring h-9 w-full rounded-[8px] border border-[var(--app-border)] bg-[var(--app-bg)] px-3 text-[13px]"
            />
            <input
              placeholder="Address"
              value={address}
              onChange={(e) => setAddress(e.target.value)}
              className="focus-ring h-9 w-full rounded-[8px] border border-[var(--app-border)] bg-[var(--app-bg)] px-3 text-[13px]"
            />
            <button
              type="submit"
              disabled={createMut.isPending}
              className="h-9 w-full rounded-[8px] bg-[var(--accent)] text-[13px] font-medium text-[var(--accent-ink)] hover:bg-[var(--accent-hover)]"
            >
              Add branch
            </button>
          </form>
        )}
      </div>
    </AppShell>
  );
}
