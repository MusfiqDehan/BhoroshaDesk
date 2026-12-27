const DEFAULT_ROOT_DOMAINS = ["localhost", "bhoroshadesk.musfiqdehan.com"];

export function extractSubdomainSlug(
  host: string | null | undefined,
  configuredRootDomain?: string
): string | null {
  if (!host) return null;
  const hostname = host.split(":", 1)[0].toLowerCase().trim().replace(/\.$/, "");
  if (!hostname || hostname === "127.0.0.1") return null;

  const roots = new Set<string>(DEFAULT_ROOT_DOMAINS);
  const envRoot = (configuredRootDomain ?? process.env.NEXT_PUBLIC_ROOT_DOMAIN ?? "")
    .toLowerCase()
    .trim();
  if (envRoot) roots.add(envRoot);

  if (roots.has(hostname)) return null;

  const sortedRoots = Array.from(roots).sort((a, b) => b.length - a.length);
  for (const root of sortedRoots) {
    const suffix = `.${root}`;
    if (hostname.endsWith(suffix)) {
      const sub = hostname.slice(0, -suffix.length);
      if (sub && !sub.includes(".") && sub !== "www" && sub !== "api") {
        return sub;
      }
    }
  }
  return null;
}

export function getBrowserSubdomainSlug(): string | null {
  if (typeof window === "undefined") return null;
  return extractSubdomainSlug(window.location.host);
}
