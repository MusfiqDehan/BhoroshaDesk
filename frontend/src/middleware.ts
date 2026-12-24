import { NextRequest, NextResponse } from "next/server";

const ROOT_DOMAIN = process.env.NEXT_PUBLIC_ROOT_DOMAIN || "localhost";

export function middleware(req: NextRequest) {
  const host = (req.headers.get("host") || "").split(":")[0].toLowerCase();
  const res = NextResponse.next();

  // Detect brand subdomain (e.g. aurora.bhoroshadesk.musfiqdehan.com or aurora.localhost)
  for (const suffix of [`.${ROOT_DOMAIN}`, ".localhost"]) {
    if (host.endsWith(suffix)) {
      const slug = host.slice(0, -suffix.length);
      if (slug && !slug.includes(".") && slug !== "www" && slug !== "api") {
        res.headers.set("x-tenant-slug", slug);
        res.cookies.set("bd_tenant_slug", slug, { sameSite: "lax", path: "/" });
        break;
      }
    }
  }
  return res;
}

export const config = {
  matcher: ["/((?!_next/static|_next/image|favicon.ico|api/health).*)"],
};
