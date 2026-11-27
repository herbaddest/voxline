"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { credits } from "@/lib/format";
import type { Wallet } from "@/lib/types";
import { Logo } from "./logo";
import { Button, ButtonLink, Container, cx } from "./ui";

const SERVICES = [
  { href: "/numbers", label: "Numbers" },
  { href: "/proxies", label: "Proxies" },
  { href: "/rdps", label: "RDPs" },
];
/** Visitors only see the public catalogue; account pages appear once signed in. */
const PUBLIC_NAV = SERVICES;
const ACCOUNT_NAV = [
  { href: "/dashboard", label: "Dashboard" },
  ...SERVICES,
  { href: "/progress", label: "Progress" },
  { href: "/my-services", label: "My Services" },
  { href: "/wallet", label: "Credits" },
  { href: "/account", label: "Account" },
];

function isActive(pathname: string, href: string) {
  return href === "/" ? pathname === "/" : pathname === href || pathname.startsWith(href + "/");
}

export function SiteHeader() {
  const pathname = usePathname();
  const { user, loading, logout } = useAuth();
  const [open, setOpen] = useState(false);

  useEffect(() => setOpen(false), [pathname]);
  // Credit balance, refreshed on every navigation (orders and refunds change it).
  const [balance, setBalance] = useState<number | null>(null);
  useEffect(() => {
    if (!user) return setBalance(null);
    let live = true;
    api<Wallet>("/api/wallet").then((w) => live && setBalance(w.balance)).catch(() => {});
    return () => { live = false; };
  }, [user, pathname]);
  const NAV = user ? ACCOUNT_NAV : PUBLIC_NAV;
  // The sign-in / sign-up pages have their own tabs; don't repeat those buttons in the header there.
  const onAuthPage = pathname === "/login" || pathname === "/register";
  const showAuthButtons = !loading && !user && !onAuthPage;

  return (
    <header className="border-b border-line bg-panel">
      <Container className="flex h-14 items-center justify-between gap-6">
        <div className="flex items-center gap-8">
          <Logo />
          <nav className="hidden items-center gap-1 md:flex">
            {NAV.map((n) => (
              <Link
                key={n.href}
                href={n.href}
                className={cx(
                  "rounded px-2.5 py-1.5 text-[13px] transition-colors",
                  isActive(pathname, n.href) ? "bg-subtle font-medium text-ink" : "text-muted hover:text-ink",
                )}
              >
                {n.label}
              </Link>
            ))}
          </nav>
        </div>
        <div className="hidden items-center gap-2 md:flex">
          {showAuthButtons && (
            <>
              <ButtonLink href="/login" variant="ghost" size="sm">
                Sign in
              </ButtonLink>
              <ButtonLink href="/register" size="sm">
                Create account
              </ButtonLink>
            </>
          )}
          {user && (
            <Link href="/wallet" className="rounded border border-line px-2.5 py-1 text-[13px] tabular hover:bg-subtle" title="Your credits (1 credit = $1)">
              {balance === null ? "—" : credits(balance)} <span className="text-muted">credits</span>
            </Link>
          )}
          {user && (
            <Button variant="ghost" size="sm" onClick={logout}>
              Sign out
            </Button>
          )}
        </div>
        {/* Phones: the two sign-in buttons stay visible next to the menu instead of being hidden inside it. */}
        {showAuthButtons && (
          <div className="ml-auto flex items-center gap-1.5 md:hidden">
            <ButtonLink href="/login" variant="ghost" size="sm" className="px-2">
              Sign in
            </ButtonLink>
            <ButtonLink href="/register" size="sm" className="px-2.5">
              Sign up
            </ButtonLink>
          </div>
        )}
        {user && (
          <Link href="/wallet" className="ml-auto text-[13px] tabular md:hidden">
            {balance === null ? "—" : credits(balance)} <span className="text-muted">credits</span>
          </Link>
        )}
        <button
          className="rounded border border-line px-2.5 py-1 text-[13px] md:hidden"
          onClick={() => setOpen((o) => !o)}
          aria-expanded={open}
          aria-label="Toggle menu"
        >
          {open ? "Close" : "Menu"}
        </button>
      </Container>
      {open && (
        <nav className="border-t border-line md:hidden">
          <Container className="flex flex-col py-2">
            {NAV.map((n) => (
              <Link key={n.href} href={n.href} className={cx("rounded px-2 py-2.5 text-sm", isActive(pathname, n.href) ? "bg-subtle font-medium" : "text-ink")}>
                {n.label}
              </Link>
            ))}
            {user && (
              <button onClick={logout} className="mt-2 rounded border-t border-line px-2 pt-3 pb-2.5 text-left text-sm text-ink">
                Sign out
              </button>
            )}
          </Container>
        </nav>
      )}
    </header>
  );
}
