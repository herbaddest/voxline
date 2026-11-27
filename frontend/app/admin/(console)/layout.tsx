"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import { BackBar } from "@/components/back-button";
import { LogoFull } from "@/components/logo";
import { RequireAuth } from "@/components/require-auth";
import { Container, cx } from "@/components/ui";
import { useAuth } from "@/lib/auth";

const LINKS = [
  ["/admin", "Overview"],
  ["/admin/orders", "Orders"],
  ["/admin/numbers", "Numbers"],
  ["/admin/number-services", "Number services"],
  ["/admin/proxies", "Proxies"],
  ["/admin/rdps", "RDP plans"],
  ["/admin/pricing", "Pricing"],
  ["/admin/countries", "Countries"],
  ["/admin/transactions", "Transactions"],
  ["/admin/users", "Users"],
];

function AdminHeader() {
  const pathname = usePathname();
  const { user, logout } = useAuth();
  const [open, setOpen] = useState(false);
  useEffect(() => setOpen(false), [pathname]);

  return (
    <header className="border-b border-line bg-panel">
      <Container className="flex h-14 items-center justify-between gap-4">
        <Link href="/admin" aria-label="Voxline admin overview" className="flex shrink-0 items-center gap-3">
          <LogoFull height={24} />
          <span className="border-l border-line pl-3 text-[13px] text-muted">Admin console</span>
        </Link>
        <div className="hidden items-center gap-4 text-[13px] md:flex">
          {user && <span className="max-w-56 truncate text-muted">{user.email}</span>}
          <Link href="/" className="text-muted hover:text-ink">View site</Link>
          <button onClick={logout} className="rounded border border-line-strong px-2.5 py-1 hover:bg-subtle">Sign out</button>
        </div>
        <button
          className="rounded border border-line px-2.5 py-1 text-[13px] md:hidden"
          onClick={() => setOpen((o) => !o)}
          aria-expanded={open}
          aria-label="Toggle account menu"
        >
          {open ? "Close" : "Account"}
        </button>
      </Container>
      {open && (
        <Container className="flex flex-col gap-1 border-t border-line py-2 text-sm md:hidden">
          {user && <p className="truncate px-2 py-2 text-muted">{user.email}</p>}
          <Link href="/" className="rounded px-2 py-2.5">View site</Link>
          <button onClick={logout} className="rounded px-2 py-2.5 text-left">Sign out</button>
        </Container>
      )}
      <nav className="border-t border-line bg-[#fbfaf8]" aria-label="Admin">
        <Container className="flex items-center gap-1 overflow-x-auto py-2">
          {LINKS.map(([href, label]) => {
            const active = href === "/admin" ? pathname === "/admin" : pathname.startsWith(href);
            return (
              <Link key={href} href={href} className={cx("rounded px-2.5 py-1 text-[13px] whitespace-nowrap", active ? "bg-panel font-medium shadow-[0_0_0_1px_#e9e6de]" : "text-muted hover:text-ink")}>
                {label}
              </Link>
            );
          })}
        </Container>
      </nav>
    </header>
  );
}

/** Admin console: its own header and navigation, separate from the customer site. */
export default function AdminLayout({ children }: { children: React.ReactNode }) {
  return (
    <RequireAuth admin>
      <AdminHeader />
      <main className="flex-1 pb-12">
        <BackBar />
        {children}
      </main>
    </RequireAuth>
  );
}
