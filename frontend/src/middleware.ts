import { NextRequest, NextResponse } from "next/server";
import { extractSubdomainSlug } from "@/lib/subdomain";

const ROOT_DOMAIN = process.env.NEXT_PUBLIC_ROOT_DOMAIN || "localhost";

export function middleware(req: NextRequest) {
  const host = req.headers.get("x-forwarded-host") || req.headers.get("host") || "";
  const slug = extractSubdomainSlug(host, ROOT_DOMAIN);
  const { pathname } = req.nextUrl;

  if (slug) {
    // Brand sub-subdomains only serve that brand's workspace & login (never platform admin or multi-brand landing)
    if (pathname === "/" || pathname.startsWith("/platform")) {
      const url = req.nextUrl.clone();
      url.pathname = "/app";
      const redirectRes = NextResponse.redirect(url);
      redirectRes.headers.set("x-tenant-slug", slug);
      redirectRes.cookies.set("bd_tenant_slug", slug, { sameSite: "lax", path: "/" });
      return redirectRes;
    }

    const res = NextResponse.next();
    res.headers.set("x-tenant-slug", slug);
    res.cookies.set("bd_tenant_slug", slug, { sameSite: "lax", path: "/" });
    return res;
  }

  const res = NextResponse.next();
  if (req.cookies.has("bd_tenant_slug")) {
    res.cookies.delete("bd_tenant_slug");
  }
  return res;
}

export const config = {
  matcher: ["/((?!_next/static|_next/image|favicon.ico|icon.png|apple-icon.png|brand-logo.png|api/health).*)"],
};
