import { NextResponse, type NextRequest } from "next/server";

const PROTECTED = ["/dashboard", "/progress", "/my-services", "/my-numbers", "/wallet", "/account", "/checkout", "/admin"];
const COOKIE = "voxline_session";

// Fast redirect for signed-out visitors. Real authorisation happens in the FastAPI backend.
export function middleware(req: NextRequest) {
  const { pathname, search } = req.nextUrl;
  if (pathname === "/admin/login") return NextResponse.next();
  if (PROTECTED.some((p) => pathname === p || pathname.startsWith(p + "/")) && !req.cookies.get(COOKIE)) {
    const url = req.nextUrl.clone();
    url.pathname = pathname === "/admin" || pathname.startsWith("/admin/") ? "/admin/login" : "/login";
    url.search = `?next=${encodeURIComponent(pathname + search)}`;
    return NextResponse.redirect(url);
  }
  return NextResponse.next();
}

// Node.js runtime, not Edge: Vercel Services (one project for the site and the API) does not support Edge functions.
export const config = { runtime: "nodejs", matcher: ["/((?!api|_next|favicon.ico).*)"] };
