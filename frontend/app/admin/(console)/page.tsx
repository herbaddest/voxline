"use client";

import Link from "next/link";
import { useState } from "react";
import { OrderStatusBadge, ServiceTypeBadge } from "@/components/status";
import { Badge, Button, Container, ErrorText, Loading, Notice, PageHeader, Panel, PanelHeader, Table, Td, Th } from "@/components/ui";
import { api } from "@/lib/api";
import { credits, money, relative } from "@/lib/format";
import { useApi } from "@/lib/use-api";
import type { AdminOrder, AdminStats, Page } from "@/lib/types";
import { Price } from "@/components/price";

export default function AdminOverview() {
  const stats = useApi<AdminStats>("/api/admin/stats");
  const open = useApi<Page<AdminOrder>>("/api/admin/orders?page_size=8");
  const [maint, setMaint] = useState("");

  const s = stats.data;
  const cards: [string, string | number][] = s
    ? [
        ["Users", s.users],
        ["Numbers available", `${s.numbers_available} / ${s.numbers_total}`],
        ["Numbers assigned", s.numbers_assigned],
        ["Active proxies", s.proxies_active],
        ["Active RDPs", s.rdps_active],
        ["Listed products", `${s.proxy_products_active} proxy · ${s.rdp_plans_active} RDP`],
        ["Open orders", s.orders_open],
        ["Paid order value", credits(s.revenue_paid)],
        ["Credits sold", `${credits(s.credits_sold)} · ${money(s.deposits_success, s.currency)} charged`],
        ["Unspent credits", credits(s.credits_outstanding)],
      ]
    : [];

  return (
    <Container className="py-8">
      <PageHeader
        title="Overview"
        action={
          <Button size="sm" variant="secondary" onClick={async () => {
            const r = await api<{ expired_reservations: number; ended_terms: number }>("/api/admin/maintenance/run", { method: "POST" });
            setMaint(`Expired ${r.expired_reservations} reservation(s), closed ${r.ended_terms} ended term(s).`);
            stats.reload(); open.reload();
          }}>
            Run housekeeping
          </Button>
        }
      />
      {maint && <Notice tone="ok" className="mb-4">{maint}</Notice>}
      {s && s.deliveries_pending > 0 && (
        <Notice tone="warn" className="mb-4" title={`${s.deliveries_pending} paid proxy/RDP order${s.deliveries_pending === 1 ? "" : "s"} awaiting delivery`}>
          Add access details and mark them active from <Link href="/admin/orders?awaiting=1" className="underline">Orders → Awaiting delivery</Link>.
        </Notice>
      )}
      {stats.error && <ErrorText>{stats.error.message}</ErrorText>}
      {!s ? <Loading /> : (
        <>
          <div className="mb-6 grid gap-px overflow-hidden rounded-md border border-line bg-line sm:grid-cols-3 lg:grid-cols-5">
            {cards.map(([label, value]) => (
              <div key={label} className="bg-panel px-4 py-3.5">
                <p className="text-xs text-muted">{label}</p>
                <p className="mt-1 text-[17px] font-semibold tabular">{value}</p>
              </div>
            ))}
          </div>
          <div className="mb-6 grid gap-3 md:grid-cols-3">
            <Notice tone={s.payments_configured ? "ok" : "warn"} title={`M-Pesa (Palpluss): ${s.payments_configured ? "configured" : "not configured"}`}>
              {s.payments_configured
                ? "M-Pesa payments are on. Every payment is verified with Palpluss before credits are added."
                : "Set PALPLUSS_API_KEY (and PALPLUSS_CHANNEL_ID, PALPLUSS_WEBHOOK_SECRET) on the backend to take M-Pesa payments. Customers see a clear notice until then."}
            </Notice>
            <Notice tone={s.telecom_provider === "none" ? "neutral" : "ok"} title={`Telecom provider: ${s.telecom_provider === "none" ? "none connected" : s.telecom_provider}`}>
              {s.telecom_provider === "none" ? "Numbers are provisioned manually. SMS and calls stay disabled for customers until a provider adapter is connected." : "Provider adapter active."}
            </Notice>
            <Notice tone="neutral" title={`Proxy / RDP fulfilment: ${s.proxy_provider} / ${s.rdp_provider}`}>
              {s.proxy_provider === "manual" && s.rdp_provider === "manual"
                ? "Paid orders wait for an admin to add access details. Set PROXY_PROVIDER / RDP_PROVIDER once an upstream adapter is implemented."
                : "Automatic provisioning is enabled for at least one category."}
            </Notice>
          </div>
        </>
      )}
      <Panel padded={false}>
        <PanelHeader title="Recent orders" action={<Link href="/admin/orders" className="text-[13px] text-accent">All orders →</Link>} />
        {open.data && (
          <Table>
            <thead><tr><Th>Reference</Th><Th>Customer</Th><Th>Item</Th><Th>Status</Th><Th>Updated</Th><Th className="text-right">Amount</Th></tr></thead>
            <tbody>
              {open.data.items.map((o) => (
                <tr key={o.id}>
                  <Td className="font-mono text-xs"><Link href={`/admin/orders?q=${o.reference}`} className="text-accent">{o.reference}</Link></Td>
                  <Td className="text-[13px]">{o.user_email}</Td>
                  <Td className="text-[13px]"><span className="flex items-center gap-2"><ServiceTypeBadge type={o.service_type} /><span className={o.service_type === "number" ? "font-mono" : ""}>{o.item_label}</span></span></Td>
                  <Td><OrderStatusBadge status={o.status} /></Td>
                  <Td className="text-[13px] text-muted">{relative(o.status_updated_at)}</Td>
                  <Td className="whitespace-nowrap"><Price usd={o.price_usd} kes={o.price_kes} size="sm" align="right" /></Td>
                </tr>
              ))}
              {open.data.items.length === 0 && <tr><Td className="text-muted">No orders yet.</Td></tr>}
            </tbody>
          </Table>
        )}
      </Panel>
      <p className="mt-4 text-xs text-muted"><Badge>Tip</Badge> API documentation is available at <a href="/api/docs" className="underline">/api/docs</a>.</p>
    </Container>
  );
}
