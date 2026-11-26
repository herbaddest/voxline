"use client";

import Link from "next/link";
import { Price } from "@/components/price";
import { RequireAuth } from "@/components/require-auth";
import { OrderStatusBadge, ServiceTypeBadge } from "@/components/status";
import { ButtonLink, Container, ErrorText, IsoTag, Loading, Notice, Panel, PanelHeader, cx } from "@/components/ui";
import { useAuth } from "@/lib/auth";
import { amount, credits, date, kes, prettyNumber, relative } from "@/lib/format";
import { labelClass } from "@/lib/services";
import type { MyNumber, MyProxy, MyRDP, Order, Page, Wallet, WalletEntry } from "@/lib/types";
import { useApi } from "@/lib/use-api";

const GET_SERVICE = [
  { href: "/numbers", title: "Get a number", body: "For WhatsApp, Telegram and more, or general use" },
  { href: "/proxies", title: "Get a proxy", body: "HTTP, HTTPS and SOCKS5 by country" },
  { href: "/rdps", title: "Get an RDP server", body: "Windows and Linux remote desktops" },
];

const DAY = 86_400_000;

type Expiring = { key: string; label: string; href: string; expires: string };

function Stat({ label, children, href, link }: { label: string; children: React.ReactNode; href: string; link: string }) {
  return (
    <div className="flex flex-col bg-panel p-5">
      <p className="text-[13px] text-muted">{label}</p>
      <div className="mt-1 flex-1">{children}</div>
      <Link href={href} className="mt-3 text-[13px] font-medium text-accent hover:text-accent-dark">{link} →</Link>
    </div>
  );
}

function Dashboard() {
  const { user } = useAuth();
  const wallet = useApi<Wallet>("/api/wallet");
  const open = useApi<Page<Order>>("/api/progress?open_only=true&page_size=5");
  const ledger = useApi<Page<WalletEntry>>("/api/wallet/ledger?page_size=5");
  const numbers = useApi<MyNumber[]>("/api/my-services/numbers");
  const proxies = useApi<MyProxy[]>("/api/my-services/proxies");
  const rdps = useApi<MyRDP[]>("/api/my-services/rdps");

  const servicesReady = numbers.data && proxies.data && rdps.data;
  const active = servicesReady
    ? {
        numbers: numbers.data!.filter((n) => n.status === "assigned").length,
        proxies: proxies.data!.filter((p) => p.service_status === "active").length,
        rdps: rdps.data!.filter((r) => r.service_status === "active").length,
      }
    : null;
  const activeTotal = active ? active.numbers + active.proxies + active.rdps : 0;

  // Active services that run out within the next 7 days.
  const now = Date.now();
  const soon = (iso: string | null) => !!iso && new Date(iso).getTime() - now < 7 * DAY && new Date(iso).getTime() > now;
  const expiring: Expiring[] = servicesReady
    ? [
        ...numbers.data!.filter((n) => n.status === "assigned" && soon(n.expires_at)).map((n) => ({ key: `n${n.id}`, label: prettyNumber(n.number, n.country.dial_code), href: `/my-services/numbers/${n.id}`, expires: n.expires_at! })),
        ...proxies.data!.filter((p) => p.service_status === "active" && soon(p.expires_at)).map((p) => ({ key: `p${p.id}`, label: p.product_name, href: `/my-services/proxies/${p.id}`, expires: p.expires_at! })),
        ...rdps.data!.filter((r) => r.service_status === "active" && soon(r.expires_at)).map((r) => ({ key: `r${r.id}`, label: r.plan_name, href: `/my-services/rdps/${r.id}`, expires: r.expires_at! })),
      ].sort((a, b) => a.expires.localeCompare(b.expires))
    : [];

  // The active service that runs out first, for the "Next expiry" figure.
  const nextExpiry: Expiring | null = servicesReady
    ? [
        ...numbers.data!.filter((n) => n.status === "assigned" && n.expires_at).map((n) => ({ key: `n${n.id}`, label: prettyNumber(n.number, n.country.dial_code), href: `/my-services/numbers/${n.id}`, expires: n.expires_at! })),
        ...proxies.data!.filter((p) => p.service_status === "active" && p.expires_at).map((p) => ({ key: `p${p.id}`, label: p.product_name, href: `/my-services/proxies/${p.id}`, expires: p.expires_at! })),
        ...rdps.data!.filter((r) => r.service_status === "active" && r.expires_at).map((r) => ({ key: `r${r.id}`, label: r.plan_name, href: `/my-services/rdps/${r.id}`, expires: r.expires_at! })),
      ].sort((a, b) => a.expires.localeCompare(b.expires))[0] ?? null
    : null;

  const firstName = user?.full_name.split(" ")[0] ?? "";

  return (
    <Container className="py-8">
      <div className="mb-6">
        <h1 className="text-xl font-semibold tracking-tight">Dashboard</h1>
        <p className="mt-1 text-[13px] text-muted">Welcome back{firstName && `, ${firstName}`}.</p>
      </div>

      <section className="grid gap-px overflow-hidden rounded-md border border-line bg-line sm:grid-cols-3">
        <Stat label="Credits" href="/wallet" link="Top up">
          {wallet.error ? (
            <ErrorText>{wallet.error.message}</ErrorText>
          ) : wallet.data ? (
            <>
              <p className="text-xl font-semibold tabular">{credits(wallet.data.balance)}</p>
              <p className="text-xs text-muted tabular">≈ {kes(wallet.data.balance_kes)} at today&apos;s rate</p>
            </>
          ) : (
            <p className="text-xl text-muted">—</p>
          )}
        </Stat>
        <Stat label="Active services" href="/my-services" link="My Services">
          <p className="text-xl font-semibold tabular">{active ? activeTotal : "—"}</p>
          {active && (
            <p className="text-xs text-muted">
              {active.numbers} {active.numbers === 1 ? "number" : "numbers"} · {active.proxies} {active.proxies === 1 ? "proxy" : "proxies"} · {active.rdps} {active.rdps === 1 ? "RDP" : "RDPs"}
            </p>
          )}
        </Stat>
        <Stat label="Next expiry" href={nextExpiry?.href ?? "/my-services"} link={nextExpiry ? "View service" : "My Services"}>
          {!servicesReady ? (
            <p className="text-xl text-muted">—</p>
          ) : nextExpiry ? (
            <>
              <p className="text-xl font-semibold tabular">{date(nextExpiry.expires)}</p>
              <p className="truncate text-xs text-muted">{nextExpiry.label}</p>
            </>
          ) : (
            <>
              <p className="text-xl font-semibold">—</p>
              <p className="text-xs text-muted">No active service with an end date</p>
            </>
          )}
        </Stat>
      </section>

      {expiring.length > 0 && (
        <Notice tone="warn" title={expiring.length === 1 ? "A service expires soon" : `${expiring.length} services expire soon`} className="mt-6">
          <ul className="mt-1 space-y-0.5">
            {expiring.map((e) => (
              <li key={e.key}>
                <Link href={e.href} className="underline">{e.label}</Link> expires {date(e.expires)}.
              </li>
            ))}
          </ul>
        </Notice>
      )}

      <div className="mt-6 grid gap-6 lg:grid-cols-[1fr_340px]">
        <Panel padded={false} className="h-fit">
          <PanelHeader title={open.data && open.data.total > 0 ? `Orders in progress (${open.data.total})` : "Orders in progress"} action={<Link href="/progress" className="text-[13px] text-accent hover:text-accent-dark">All orders →</Link>} />
          {open.error ? (
            <div className="p-5"><ErrorText>{open.error.message}</ErrorText></div>
          ) : !open.data ? (
            <Loading />
          ) : open.data.items.length === 0 ? (
            <p className="px-5 py-8 text-center text-[13px] text-muted">No open orders. New orders appear here until they are delivered.</p>
          ) : (
            <ul className="divide-y divide-line">
              {open.data.items.map((o) => (
                <li key={o.reference}>
                  <Link href={`/progress/${o.reference}`} className="flex flex-wrap items-center justify-between gap-3 px-5 py-3.5 hover:bg-[#fbfaf8]">
                    <div className="min-w-0">
                      <div className="flex flex-wrap items-center gap-2">
                        <ServiceTypeBadge type={o.service_type} />
                        <OrderStatusBadge status={o.status} />
                        <span className="font-mono text-xs text-muted">{o.reference}</span>
                      </div>
                      <div className="mt-1 flex items-center gap-2">
                        <IsoTag iso={o.country_iso} />
                        <span className={cx("truncate font-medium", labelClass(o.service_type))}>{o.item_label}</span>
                      </div>
                      <p className="mt-0.5 text-xs text-muted">Updated {relative(o.status_updated_at)}</p>
                    </div>
                    <Price usd={o.price_usd} kes={o.price_kes} size="sm" align="right" />
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </Panel>

        <div className="space-y-6">
          <Panel padded={false}>
            <PanelHeader title="Get a service" />
            <ul className="divide-y divide-line">
              {GET_SERVICE.map((s) => (
                <li key={s.href}>
                  <Link href={s.href} className="group flex items-center justify-between gap-3 px-5 py-3 hover:bg-[#fbfaf8]">
                    <span>
                      <span className="block text-sm font-medium">{s.title}</span>
                      <span className="block text-xs text-muted">{s.body}</span>
                    </span>
                    <span className="text-accent group-hover:text-accent-dark" aria-hidden>→</span>
                  </Link>
                </li>
              ))}
            </ul>
          </Panel>

          <Panel padded={false}>
            <PanelHeader title="Recent credit activity" action={<Link href="/wallet" className="text-[13px] text-accent hover:text-accent-dark">Credits →</Link>} />
            {ledger.error ? (
              <div className="p-5"><ErrorText>{ledger.error.message}</ErrorText></div>
            ) : !ledger.data ? (
              <Loading />
            ) : ledger.data.items.length === 0 ? (
              <div className="px-5 py-6 text-center">
                <p className="text-[13px] text-muted">No activity yet.</p>
                <ButtonLink href="/wallet" size="sm" variant="secondary" className="mt-3">Top up credits</ButtonLink>
              </div>
            ) : (
              <ul className="divide-y divide-line">
                {ledger.data.items.map((e) => (
                  <li key={e.id} className="flex items-start justify-between gap-3 px-5 py-3">
                    <div className="min-w-0">
                      <p className="truncate text-[13px]">{e.description}</p>
                      <p className="text-xs text-muted">{date(e.created_at)}</p>
                    </div>
                    <span className={cx("whitespace-nowrap text-[13px] font-medium tabular", e.entry_type === "credit" ? "text-ok" : "text-ink")}>
                      {e.entry_type === "credit" ? "+" : "−"}{amount(e.amount, e.currency)}
                    </span>
                  </li>
                ))}
              </ul>
            )}
          </Panel>
        </div>
      </div>
    </Container>
  );
}

export default function DashboardPage() {
  return (
    <RequireAuth>
      <Dashboard />
    </RequireAuth>
  );
}
