"use client";

import Link from "next/link";
import { useState } from "react";
import { TxStatusBadge } from "@/components/status";
import { Button, Container, EmptyState, ErrorText, Input, Loading, PageHeader, Pagination, Panel, Select, Table, Td, Th } from "@/components/ui";
import { api, ApiError, qs } from "@/lib/api";
import { credits, dateTime, gatewayLabel, money, rateLabel } from "@/lib/format";
import { useApi } from "@/lib/use-api";
import type { AdminTransaction, Page } from "@/lib/types";

export default function AdminTransactionsPage() {
  const [q, setQ] = useState("");
  const [status, setStatus] = useState("");
  const [page, setPage] = useState(1);
  const [checking, setChecking] = useState<number | null>(null);
  const [error, setError] = useState("");
  const list = useApi<Page<AdminTransaction>>(`/api/admin/transactions${qs({ q, status, page, page_size: 50 })}`);

  async function check(t: AdminTransaction) {
    setChecking(t.id);
    setError("");
    try {
      const updated = await api<AdminTransaction>(`/api/admin/transactions/${t.id}/check`, { method: "POST" });
      list.setData((d) => (d ? { ...d, items: d.items.map((x) => (x.id === t.id ? updated : x)) } : d));
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Check failed");
    } finally {
      setChecking(null);
    }
  }

  return (
    <Container className="py-8">
      <PageHeader
        title="Transactions"
        description="M-Pesa payments through Palpluss (older rows: Paystack). Credits are added only after the payment is verified with Palpluss — see “Credited”."
      />
      <div className="mb-3 grid gap-2 sm:grid-cols-[1fr_200px]">
        <Input placeholder="Reference, email, phone or M-Pesa receipt" value={q} onChange={(e) => { setQ(e.target.value); setPage(1); }} />
        <Select value={status} onChange={(e) => { setStatus(e.target.value); setPage(1); }}>
          <option value="">All statuses</option>
          <option value="pending">Pending</option>
          <option value="success">Successful</option>
          <option value="failed">Failed</option>
          <option value="cancelled">Cancelled</option>
          <option value="abandoned">Expired</option>
        </Select>
      </div>
      <ErrorText>{error}</ErrorText>
      <Panel padded={false}>
        {list.error && <div className="p-5"><ErrorText>{list.error.message}</ErrorText></div>}
        {list.loading && !list.data ? <Loading /> : list.data?.items.length === 0 ? <EmptyState title="No transactions" /> : list.data && (
          <>
            <Table>
              <thead>
                <tr>
                  <Th>Date</Th><Th>Reference</Th><Th>Customer</Th><Th>For</Th><Th>Provider</Th><Th>Status</Th>
                  <Th>Receipt</Th><Th className="text-right">Credits</Th><Th className="text-right">Amount</Th><Th>Credited</Th><Th />
                </tr>
              </thead>
              <tbody>
                {list.data.items.map((t) => (
                  <tr key={t.id}>
                    <Td className="text-[13px] whitespace-nowrap text-muted">{dateTime(t.created_at)}</Td>
                    <Td className="font-mono text-xs">
                      {t.reference}
                      {t.gateway_transaction_id && <span className="block text-[10px] text-muted" title="Palpluss transaction ID">{t.gateway_transaction_id}</span>}
                    </Td>
                    <Td className="text-[13px]">
                      {t.user_name && <span className="block">{t.user_name}</span>}
                      <span className="block text-muted">{t.user_email}</span>
                    </Td>
                    <Td className="text-[13px]">
                      {t.order_reference ? (
                        <Link href={`/admin/orders?q=${encodeURIComponent(t.order_reference)}`} className="text-accent">Order {t.order_reference}</Link>
                      ) : (
                        <span className="text-muted">Credit pack</span>
                      )}
                    </Td>
                    <Td className="text-[13px] whitespace-nowrap">
                      {gatewayLabel(t.gateway)}
                      {t.gateway === "palpluss" && <span className="block text-xs text-muted">via Palpluss</span>}
                      {t.phone && <span className="block text-xs tabular text-muted">{t.phone}</span>}
                      {t.livemode === false && <span className="block text-xs font-medium text-warn">TEST</span>}
                    </Td>
                    <Td>
                      <TxStatusBadge status={t.status} />
                      {t.provider_status && t.status === "pending" && <span className="block text-xs text-muted">{t.provider_status}</span>}
                      {t.gateway_response && <span className="block max-w-56 text-xs text-muted">{t.gateway_response}</span>}
                      {t.result_code && t.result_code !== "0" && <span className="block text-xs text-muted">Code {t.result_code}</span>}
                    </Td>
                    <Td className="font-mono text-xs">{t.mpesa_receipt || "—"}</Td>
                    <Td className="text-right tabular whitespace-nowrap">{t.amount_usd ? credits(t.amount_usd) : "—"}</Td>
                    <Td className="text-right tabular whitespace-nowrap text-muted">
                      {money(t.amount, t.currency)}
                      {t.amount_paid !== null && t.amount_paid !== t.amount && <span className="block text-xs text-bad">paid {money(t.amount_paid, t.currency)}</span>}
                      {t.fee_amount > 0 && <span className="block text-xs">fee {money(t.fee_amount, t.currency)}</span>}
                      {t.fx_rate && <span className="block text-xs">{rateLabel(t.fx_rate)}</span>}
                    </Td>
                    <Td className="text-[13px] text-muted whitespace-nowrap">{t.processed_at ? dateTime(t.processed_at) : "—"}</Td>
                    <Td className="text-right">
                      {t.gateway === "palpluss" && t.status === "pending" && (
                        <Button size="sm" variant="secondary" loading={checking === t.id} onClick={() => check(t)}>Check</Button>
                      )}
                    </Td>
                  </tr>
                ))}
              </tbody>
            </Table>
            <Pagination page={page} pageSize={50} total={list.data.total} onPage={setPage} />
          </>
        )}
      </Panel>
    </Container>
  );
}
