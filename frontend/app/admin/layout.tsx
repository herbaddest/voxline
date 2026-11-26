"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { RequireAuth } from "@/components/require-auth";
import { Container, cx } from "@/components/ui";

const LINKS = [
  ["/admin", "Overview"],
  ["/admin/orders", "Orders"],
  ["/admin/numbers", "Numbers"],
  ["/admin/proxies", "Proxies"],
  ["/admin/rdps", "RDP plans"],
  ["/admin/pricing", "Pricing"],
  ["/admin/countries", "Countries"],
  ["/admin/transactions", "Transactions"],
  ["/admin/users", "Users"],
];

export default function AdminLayout({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  return (
    <RequireAuth admin>
      <div className="border-b border-line bg-[#fbfaf8]">
        <Container className="flex items-center gap-1 overflow-x-auto py-2">
          <span className="mr-3 text-xs font-semibold tracking-wide text-muted uppercase">Admin</span>
          {LINKS.map(([href, label]) => {
            const active = href === "/admin" ? pathname === "/admin" : pathname.startsWith(href);
            return (
              <Link key={href} href={href} className={cx("rounded px-2.5 py-1 text-[13px] whitespace-nowrap", active ? "bg-panel font-medium shadow-[0_0_0_1px_#e9e6de]" : "text-muted hover:text-ink")}>
                {label}
              </Link>
            );
          })}
        </Container>
      </div>
      {children}
    </RequireAuth>
  );
}
