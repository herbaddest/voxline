"use client";

import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect } from "react";
import { useAuth } from "@/lib/auth";
import { Container, cx } from "./ui";

/* Back button. Goes to the previous page when the visitor got here from inside Voxline; otherwise (opened from
   a bookmark, a new tab, Google or a notification link) it goes to the page one level up, so it never leaves the site. */

let inAppNavigations = 0;
let lastPath: string | null = null;

/** Mounted once in the root layout: counts client-side page changes. */
export function NavigationTracker() {
  const pathname = usePathname();
  useEffect(() => {
    if (lastPath !== null && lastPath !== pathname) inAppNavigations += 1;
    lastPath = pathname;
  }, [pathname]);
  return null;
}

function cameFromVoxline(): boolean {
  if (inAppNavigations > 0) return true;
  try {
    return !!document.referrer && new URL(document.referrer).origin === window.location.origin && window.history.length > 1;
  } catch {
    return false;
  }
}

/** Where "Back" leads when there is no earlier Voxline page to return to. */
export function parentOf(pathname: string, search: URLSearchParams, signedIn: boolean): string {
  const home = signedIn ? "/dashboard" : "/";
  const p = pathname.split("/").filter(Boolean);
  if (p[0] === "admin") return p.length > 1 && p[1] !== "login" ? "/admin" : "/";
  switch (p[0]) {
    case "numbers":
      return p.length > 1 ? "/numbers" : home;
    case "checkout":
      if (p[1] === "number" && p[2]) return `/numbers/${p[2]}`;
      return p[1] === "rdp" ? "/rdps" : "/proxies";
    case "my-services":
      return p.length > 2 ? `/my-services?tab=${p[1]}` : home;
    case "progress":
      return p.length > 1 ? "/progress" : home;
    case "wallet":
      return p.length > 1 ? "/wallet" : home;
    case "login":
    case "register": {
      const next = search.get("next");
      // Coming from a Buy button on a public page: back returns to that product list.
      if (next?.startsWith("/checkout/")) return parentOf(next.split("?")[0], new URLSearchParams(), false);
      return "/";
    }
    default:
      return home;
  }
}

function BackButtonInner({ fallback, className }: { fallback?: string; className?: string }) {
  const router = useRouter();
  const pathname = usePathname();
  const search = useSearchParams();
  const { user } = useAuth();
  return (
    <button
      type="button"
      onClick={() => {
        if (cameFromVoxline()) router.back();
        else router.push(fallback ?? parentOf(pathname, new URLSearchParams(search.toString()), !!user));
      }}
      className={cx(
        "inline-flex h-8 items-center gap-1.5 rounded border border-line-strong bg-panel pr-3 pl-2 text-[13px] font-medium text-ink transition-colors hover:bg-subtle",
        className,
      )}
    >
      <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
        <path d="M15 18l-6-6 6-6" />
      </svg>
      Back
    </button>
  );
}

export function BackButton(props: { fallback?: string; className?: string }) {
  return (
    <Suspense fallback={<span className="inline-block h-8" />}>
      <BackButtonInner {...props} />
    </Suspense>
  );
}

/** Pages that are a starting point and so have no back button. */
const TOP_LEVEL = new Set(["/", "/dashboard", "/admin"]);

/** Back button row shown above the content of every inner page (used by the site and admin layouts). */
export function BackBar() {
  const pathname = usePathname();
  if (TOP_LEVEL.has(pathname)) return null;
  return (
    <Container className="-mb-3 pt-5">
      <BackButton />
    </Container>
  );
}
