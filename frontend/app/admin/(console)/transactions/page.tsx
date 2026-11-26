"use client";

import { useState } from "react";
import { TxStatusBadge } from "@/components/status";
import { Container, EmptyState, ErrorText, Input, Loading, PageHeader, Pagination, Panel, Select, Table, Td, Th } from "@/components/ui";
import { qs } from "@/lib/api";
import { credits, dateTime, money } from "@/lib/format";
import { useApi } from "@/lib/use-api";
import type { AdminTransaction, Page } from "@/lib/types";

export default function AdminTransactionsPage() {
  const [q, setQ] = useState("");
  const [status, setStatus] = useState("");
  const [page, setPage] = useState(1);
  const list = useApi<Page<AdminTransaction>>(`/api/admin/transactions${qs({ q, status, page, page_size: 50 })}`);

  return (
    <Container className="py-8">
      <PageHeader title="Transactions" description="Credit pack purchases through Paystack. Credits are added only when “Credited” is set." />
      <div className="mb-3 grid gap-2 sm:grid-cols-[1fr_200px]">
        <Input placeholder="Reference or email" value={q} onChange={(e) => { setQ(e.target.value); setPage(1); }} />
        <Select value={status} onChange={(e) => { setStatus(e.target.value); setPage(1); }}>
          <option value="">All statuses</option>
          <option value="pending">Pending</option>
          <option value="success">Successful</option>
          <option value="failed">Failed</option>
          <option value="abandoned">Abandoned</option>
        </Select>
      </div>
      <Panel padded={false}>
        {list.error && <div className="p-5"><ErrorText>{list.error.message}</ErrorText></div>}
        {list.loading && !list.data ? <Loading /> : list.data?.items.length === 0 ? <EmptyState title="No transactions" /> : list.data && (
          <>
            <Table>
              <thead><tr><Th>Date</Th><Th>Reference</Th><Th>Customer</Th><Th>Status</Th><Th>Channel</Th><Th>Credited</Th><Th className="text-right">Credits</Th><Th className="text-right">Charged</Th></tr></thead>
              <tbody>
                {list.data.items.map((t) => (
                  <tr key={t.id}>
                    <Td className="text-[13px] whitespace-nowrap text-muted">{dateTime(t.created_at)}</Td>
                    <Td className="font-mono text-xs">{t.reference}</Td>
                    <Td className="text-[13px]">{t.user_email}</Td>
                    <Td><TxStatusBadge status={t.status} />{t.gateway_response && <span className="block text-xs text-muted">{t.gateway_response}</span>}</Td>
                    <Td className="text-[13px] text-muted">{t.channel || "—"}</Td>
                    <Td className="text-[13px] text-muted whitespace-nowrap">{t.processed_at ? dateTime(t.processed_at) : "—"}</Td>
                    <Td className="text-right tabular whitespace-nowrap">{t.amount_usd ? credits(t.amount_usd) : "—"}</Td>
                    <Td className="text-right tabular whitespace-nowrap text-muted">{money(t.amount, t.currency)}{t.fee_amount > 0 && <span className="block text-xs">fee {money(t.fee_amount, t.currency)}</span>}</Td>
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
