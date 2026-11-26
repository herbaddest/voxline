"use client";

import Link from "next/link";
import { useState } from "react";
import { OrderStatusBadge } from "@/components/status";
import { Badge, Button, Container, ErrorText, Loading, Notice, PageHeader, Panel, PanelHeader, Table, Td, Th } from "@/components/ui";
import { api } from "@/lib/api";
import { money, relative } from "@/lib/format";
import { useApi } from "@/lib/use-api";
import type { AdminOrder, AdminStats, Page } from "@/lib/types";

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
        ["Open orders", s.orders_open],
        ["Paid order value", money(s.revenue_paid, s.currency)],
        ["Verified deposits", money(s.deposits_success, s.currency)],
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
      {stats.error && <ErrorText>{stats.error.message}</ErrorText>}
      {!s ? <Loading /> : (
        <>
          <div className="mb-6 grid gap-px overflow-hidden rounded-md border border-line bg-line sm:grid-cols-3 lg:grid-cols-6">
            {cards.map(([label, value]) => (
              <div key={label} className="bg-panel px-4 py-3.5">
                <p className="text-xs text-muted">{label}</p>
                <p className="mt-1 text-[17px] font-semibold tabular">{value}</p>
              </div>
            ))}
          </div>
          <div className="mb-6 grid gap-3 md:grid-cols-2">
            <Notice tone={s.paystack_configured ? "ok" : "warn"} title={`Paystack: ${s.paystack_configured ? "configured" : "not configured"}`}>
              {s.paystack_configured ? "Deposits are enabled and verified server-side." : "Set PAYSTACK_SECRET_KEY on the backend to enable deposits. Users see a clear notice until then."}
            </Notice>
            <Notice tone={s.telecom_provider === "none" ? "neutral" : "ok"} title={`Telecom provider: ${s.telecom_provider === "none" ? "none connected" : s.telecom_provider}`}>
              {s.telecom_provider === "none" ? "Numbers are provisioned manually. SMS and calls stay disabled for customers until a provider adapter is connected." : "Provider adapter active."}
            </Notice>
          </div>
        </>
      )}
      <Panel padded={false}>
        <PanelHeader title="Recent orders" action={<Link href="/admin/orders" className="text-[13px] text-accent">All orders →</Link>} />
        {open.data && (
          <Table>
            <thead><tr><Th>Reference</Th><Th>Customer</Th><Th>Number</Th><Th>Status</Th><Th>Updated</Th><Th className="text-right">Amount</Th></tr></thead>
            <tbody>
              {open.data.items.map((o) => (
                <tr key={o.id}>
                  <Td className="font-mono text-xs"><Link href={`/admin/orders?q=${o.reference}`} className="text-accent">{o.reference}</Link></Td>
                  <Td className="text-[13px]">{o.user_email}</Td>
                  <Td className="font-mono text-[13px]">{o.number}</Td>
                  <Td><OrderStatusBadge status={o.status} /></Td>
                  <Td className="text-[13px] text-muted">{relative(o.status_updated_at)}</Td>
                  <Td className="text-right tabular">{money(o.amount, o.currency)}</Td>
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
