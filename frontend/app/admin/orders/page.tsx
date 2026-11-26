"use client";

import { useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";
import { Modal } from "@/components/modal";
import { OrderStatusBadge, PaymentStatusBadge, Timeline } from "@/components/status";
import { Button, Container, Dl, EmptyState, ErrorText, Field, Input, Loading, Notice, PageHeader, Pagination, Panel, Select, Table, Td, Textarea, Th } from "@/components/ui";
import { api, ApiError, qs } from "@/lib/api";
import { ORDER_STATUS_LABEL, dateTime, money, relative } from "@/lib/format";
import { useApi } from "@/lib/use-api";
import type { AdminOrder, OrderStatus, Page } from "@/lib/types";

function UpdateStatus({ order, onDone }: { order: AdminOrder; onDone: () => void }) {
  const transitions = useApi<OrderStatus[]>(`/api/admin/orders/${order.id}/transitions`);
  const [status, setStatus] = useState<OrderStatus | "">("");
  const [note, setNote] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (!status) return;
    setBusy(true);
    setError("");
    try {
      await api(`/api/admin/orders/${order.id}/status`, { method: "PATCH", body: { status, note: note || null } });
      onDone();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Update failed");
      setBusy(false);
    }
  }

  const refund = (status === "failed" || status === "cancelled") && order.payment_status === "paid" && order.status !== "active";
  return (
    <div className="space-y-5">
      <Dl items={[
        ["Customer", order.user_email],
        ["Number", <span key="n" className="font-mono">{order.number} · {order.country}</span>],
        ["Amount", money(order.amount, order.currency)],
        ["Payment", <PaymentStatusBadge key="p" status={order.payment_status} />],
        ["Current status", <OrderStatusBadge key="s" status={order.status} />],
      ]} />
      {transitions.data && transitions.data.length === 0 ? (
        <Notice tone="neutral">This order is closed. No further status changes are possible.</Notice>
      ) : (
        <form onSubmit={submit} className="space-y-3 border-t border-line pt-4">
          <Field label="Move to">
            <Select required value={status} onChange={(e) => setStatus(e.target.value as OrderStatus)}>
              <option value="">Select status…</option>
              {transitions.data?.map((s) => <option key={s} value={s}>{ORDER_STATUS_LABEL[s]}</option>)}
            </Select>
          </Field>
          <Field label="Note to customer (optional)"><Textarea maxLength={500} value={note} onChange={(e) => setNote(e.target.value)} /></Field>
          {status === "active" && <Notice tone="info">The number will be assigned to the customer and its billing period starts now. It stays “not connected” until a telecom provider activates it.</Notice>}
          {refund && <Notice tone="warn">The customer will be refunded {money(order.amount, order.currency)} to their wallet automatically.</Notice>}
          {order.status === "pending" && <p className="text-xs text-muted">Payment can only be confirmed by the customer’s wallet debit — it cannot be set manually.</p>}
          <ErrorText>{error}</ErrorText>
          <Button type="submit" loading={busy} disabled={!status}>Update status</Button>
        </form>
      )}
      <div className="border-t border-line pt-4">
        <p className="mb-3 text-[13px] font-medium">History</p>
        <Timeline events={order.events} />
      </div>
    </div>
  );
}

function OrdersView() {
  const params = useSearchParams();
  const [q, setQ] = useState(params.get("q") || "");
  const [status, setStatus] = useState("");
  const [page, setPage] = useState(1);
  const [selected, setSelected] = useState<AdminOrder | null>(null);
  const list = useApi<Page<AdminOrder>>(`/api/admin/orders${qs({ q, status, page, page_size: 50 })}`);

  return (
    <Container className="py-8">
      <PageHeader title="Orders" description="Review orders and move them through fulfilment." />
      <div className="mb-3 grid gap-2 sm:grid-cols-[1fr_200px]">
        <Input placeholder="Reference, number or email" value={q} onChange={(e) => { setQ(e.target.value); setPage(1); }} />
        <Select value={status} onChange={(e) => { setStatus(e.target.value); setPage(1); }}>
          <option value="">All statuses</option>
          {Object.entries(ORDER_STATUS_LABEL).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
        </Select>
      </div>
      <Panel padded={false}>
        {list.error && <div className="p-5"><ErrorText>{list.error.message}</ErrorText></div>}
        {list.loading && !list.data ? <Loading /> : list.data?.items.length === 0 ? <EmptyState title="No orders found" /> : list.data && (
          <>
            <Table>
              <thead><tr><Th>Reference</Th><Th>Customer</Th><Th>Number</Th><Th>Status</Th><Th>Payment</Th><Th>Created</Th><Th>Updated</Th><Th className="text-right">Amount</Th><Th /></tr></thead>
              <tbody>
                {list.data.items.map((o) => (
                  <tr key={o.id}>
                    <Td className="font-mono text-xs whitespace-nowrap">{o.reference}</Td>
                    <Td className="text-[13px]">{o.user_email}</Td>
                    <Td className="font-mono text-[13px] whitespace-nowrap">{o.number}<span className="block font-sans text-xs text-muted">{o.country}</span></Td>
                    <Td><OrderStatusBadge status={o.status} /></Td>
                    <Td><PaymentStatusBadge status={o.payment_status} /></Td>
                    <Td className="text-[13px] whitespace-nowrap text-muted">{dateTime(o.created_at)}</Td>
                    <Td className="text-[13px] whitespace-nowrap text-muted">{relative(o.status_updated_at)}</Td>
                    <Td className="text-right tabular whitespace-nowrap">{money(o.amount, o.currency)}</Td>
                    <Td className="text-right"><Button size="sm" variant="secondary" onClick={() => setSelected(o)}>Manage</Button></Td>
                  </tr>
                ))}
              </tbody>
            </Table>
            <Pagination page={page} pageSize={50} total={list.data.total} onPage={setPage} />
          </>
        )}
      </Panel>
      {selected && (
        <Modal title={`Order ${selected.reference}`} onClose={() => setSelected(null)}>
          <UpdateStatus order={selected} onDone={() => { setSelected(null); list.reload(); }} />
        </Modal>
      )}
    </Container>
  );
}

export default function AdminOrdersPage() {
  return <Suspense fallback={<Loading />}><OrdersView /></Suspense>;
}
