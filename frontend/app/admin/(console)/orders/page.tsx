"use client";

import { useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";
import { PasswordInput } from "@/components/password-input";
import { Modal } from "@/components/modal";
import { OrderStatusBadge, PaymentStatusBadge, ServiceStatusBadge, ServiceTypeBadge, Timeline } from "@/components/status";
import { Badge, Button, Container, Dl, EmptyState, ErrorText, Field, Input, Loading, Notice, PageHeader, Pagination, Panel, Select, Table, Td, Textarea, Th, cx } from "@/components/ui";
import { api, ApiError, qs } from "@/lib/api";
import { ORDER_STATUS_LABEL, amount, credits, dateTime, relative, kes, rateLabel } from "@/lib/format";
import { labelClass } from "@/lib/services";
import { useApi } from "@/lib/use-api";
import type { AdminOrder, OrderStatus, Page } from "@/lib/types";
import { Price } from "@/components/price";

const ACTIVATE_NOTE: Record<AdminOrder["service_type"], string> = {
  number: "The number is assigned to the customer and its billing period starts now.",
  proxy: "The proxy’s period starts now and the customer can view its connection details in My Services.",
  rdp: "The server’s period starts now and the customer can view the login in My Services.",
};

/* ---------------------------------------------------------------- delivery (proxy / RDP) */
function Delivery({ order, onSaved }: { order: AdminOrder; onSaved: (o: AdminOrder) => void }) {
  const isRdp = order.service_type === "rdp";
  const [f, setF] = useState({ host: "", port: isRdp ? "3389" : "", username: "", password: "", note: order.delivery_note || "" });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [open, setOpen] = useState(!order.delivery_set);
  const set = (k: keyof typeof f, v: string) => setF((p) => ({ ...p, [k]: v }));
  const closed = ["completed", "failed", "cancelled", "pending"].includes(order.status);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      const body = { host: f.host.trim(), port: Number(f.port), username: f.username || null, password: f.password || null, note: f.note || null };
      const updated = await api<AdminOrder>(`/api/admin/${isRdp ? "rdp" : "proxy"}-orders/${order.id}/delivery`, { method: "PUT", body });
      setF((p) => ({ ...p, password: "" }));
      setOpen(false);
      onSaved(updated);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not save");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-3 border-t border-line pt-4">
      <div className="flex items-center justify-between">
        <p className="text-[13px] font-medium">Access details</p>
        {order.delivery_set ? <Badge tone="ok">Added · encrypted</Badge> : <Badge tone="warn">Not added</Badge>}
      </div>
      {order.allowed_ips && order.allowed_ips.length > 0 && (
        <Notice tone="info" title="Customer IP whitelist">
          <span className="font-mono">{order.allowed_ips.join(", ")}</span>
        </Notice>
      )}
      {closed ? (
        <p className="text-xs text-muted">{order.status === "pending" ? "Available once the order is paid." : "This order is closed."}</p>
      ) : !open ? (
        <Button size="sm" variant="secondary" onClick={() => setOpen(true)}>Replace access details</Button>
      ) : (
        <form onSubmit={submit} className="space-y-3">
          <div className="grid gap-3 sm:grid-cols-[1fr_110px]">
            <Field label="Host / IP"><Input required value={f.host} onChange={(e) => set("host", e.target.value)} autoComplete="off" /></Field>
            <Field label="Port"><Input required type="number" min="1" max="65535" value={f.port} onChange={(e) => set("port", e.target.value)} /></Field>
            <Field label={`Username${isRdp ? "" : " (if used)"}`}><Input required={isRdp} value={f.username} onChange={(e) => set("username", e.target.value)} autoComplete="off" /></Field>
            <Field label="Password"><PasswordInput required={isRdp} value={f.password} onChange={(e) => set("password", e.target.value)} autoComplete="new-password" /></Field>
          </div>
          <Field label="Instructions for the customer (optional, not secret)"><Textarea maxLength={500} value={f.note} onChange={(e) => set("note", e.target.value)} /></Field>
          <p className="text-xs text-muted">Stored encrypted and shown only to the customer. Admins can replace these details but cannot read them back.</p>
          <ErrorText>{error}</ErrorText>
          <div className="flex gap-2">
            <Button type="submit" size="sm" loading={busy}>Save access details</Button>
            {order.delivery_set && <Button type="button" size="sm" variant="ghost" onClick={() => setOpen(false)}>Cancel</Button>}
          </div>
        </form>
      )}
    </div>
  );
}

function ServiceControls({ order, onSaved }: { order: AdminOrder; onSaved: (o: AdminOrder) => void }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  if (order.status !== "active" || (order.service_status !== "active" && order.service_status !== "suspended")) return null;
  const suspend = order.service_status === "active";

  async function toggle() {
    const note = suspend ? prompt("Reason shown to the customer (optional):") : null;
    if (suspend && note === null) return;
    setBusy(true);
    setError("");
    try {
      onSaved(await api<AdminOrder>(`/api/admin/${order.service_type}-orders/${order.id}/service-status`, {
        method: "PATCH", body: { service_status: suspend ? "suspended" : "active", note: note || null },
      }));
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Failed");
    } finally {
      setBusy(false);
    }
  }
  return (
    <div className="flex flex-wrap items-center justify-between gap-2 border-t border-line pt-4">
      <p className="text-[13px] text-muted">{suspend ? "Suspending hides access details until resumed." : "Service is suspended."}</p>
      <Button size="sm" variant={suspend ? "danger" : "secondary"} loading={busy} onClick={toggle}>{suspend ? "Suspend service" : "Resume service"}</Button>
      <ErrorText>{error}</ErrorText>
    </div>
  );
}

/* ---------------------------------------------------------------- status */
function ManageOrder({ initial, onChanged }: { initial: AdminOrder; onChanged: () => void }) {
  const [order, setOrder] = useState(initial);
  const transitions = useApi<OrderStatus[]>(`/api/admin/orders/${order.id}/transitions?s=${order.status}`);
  const [status, setStatus] = useState<OrderStatus | "">("");
  const [note, setNote] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const isService = order.service_type !== "number";

  function saved(o: AdminOrder) {
    setOrder(o);
    onChanged();
  }

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (!status) return;
    setBusy(true);
    setError("");
    try {
      saved(await api<AdminOrder>(`/api/admin/orders/${order.id}/status`, { method: "PATCH", body: { status, note: note || null } }));
      setStatus("");
      setNote("");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Update failed");
    } finally {
      setBusy(false);
    }
  }

  const refund = (status === "failed" || status === "cancelled") && order.payment_status === "paid" && order.status !== "active";
  const terminate = (status === "failed" || status === "cancelled") && order.status === "active";
  return (
    <div className="space-y-5">
      <Dl items={[
        ["Customer", order.user_email],
        ["Item", <span key="n" className="flex items-center justify-end gap-2"><ServiceTypeBadge type={order.service_type} /><span className={labelClass(order.service_type)}>{order.item_label}</span></span>],
        ...(order.item_detail ? [["Details", order.item_detail] as [string, React.ReactNode]] : []),
        ["Country", order.country],
        ["List price", `${order.list_currency} ${(order.list_price / 100).toLocaleString("en-US", { minimumFractionDigits: 2 })}`],
        ["Price", credits(order.price_usd)],
        ["KES reference", kes(order.price_kes)],
        ...(order.fee_amount ? [["Fees", kes(order.fee_amount)] as [string, React.ReactNode]] : []),
        ["Charged", <span key="c" className="font-medium">{amount(order.amount, order.currency)}</span>],
        ["Rate used", rateLabel(order.fx_rate)],
        ["Paid via", order.payment_status === "unpaid" ? "—" : order.payment_method === "mpesa" ? "M-Pesa (Palpluss)" : order.payment_method === "paystack" ? "Paystack (before credits)" : "Credits"],
        ["Payment", <PaymentStatusBadge key="p" status={order.payment_status} />],
        ["Order status", <OrderStatusBadge key="s" status={order.status} />],
        ...(order.service_status ? [["Service", <ServiceStatusBadge key="ss" status={order.service_status} />] as [string, React.ReactNode]] : []),
      ]} />

      {isService && <Delivery order={order} onSaved={saved} />}
      {isService && <ServiceControls order={order} onSaved={saved} />}

      {transitions.data && transitions.data.length === 0 ? (
        <Notice tone="neutral">This order is closed. No further status changes are possible.</Notice>
      ) : (
        <form onSubmit={submit} className="space-y-3 border-t border-line pt-4">
          <Field label="Move order to">
            <Select required value={status} onChange={(e) => setStatus(e.target.value as OrderStatus)}>
              <option value="">Select status…</option>
              {transitions.data?.map((s) => <option key={s} value={s}>{ORDER_STATUS_LABEL[s]}</option>)}
            </Select>
          </Field>
          <Field label="Note to customer (optional)"><Textarea maxLength={500} value={note} onChange={(e) => setNote(e.target.value)} /></Field>
          {status === "active" && <Notice tone="info">{ACTIVATE_NOTE[order.service_type]}</Notice>}
          {status === "active" && isService && !order.delivery_set && <Notice tone="warn">Add the access details above first.</Notice>}
          {refund && <Notice tone="warn">The customer’s {order.currency === "USD" ? credits(order.amount) : "payment"} will be returned to their credits automatically.</Notice>}
          {terminate && <Notice tone="warn">The active service will be terminated. No automatic refund is made after delivery.</Notice>}
          {order.status === "pending" && <p className="text-xs text-muted">Payment is confirmed only when the customer pays with credits. It cannot be set manually.</p>}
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
  const [type, setType] = useState(params.get("type") || "");
  const [awaiting, setAwaiting] = useState(params.get("awaiting") === "1");
  const [page, setPage] = useState(1);
  const [selected, setSelected] = useState<AdminOrder | null>(null);
  const list = useApi<Page<AdminOrder>>(`/api/admin/orders${qs({ q, status, service_type: type, awaiting_delivery: awaiting || undefined, page, page_size: 50 })}`);

  return (
    <Container className="py-8">
      <PageHeader title="Orders" description="Review orders across all categories and move them through fulfilment." />
      <div className="mb-3 grid gap-2 sm:grid-cols-[1fr_160px_180px_auto]">
        <Input placeholder="Reference, item or email" value={q} onChange={(e) => { setQ(e.target.value); setPage(1); }} />
        <Select value={type} onChange={(e) => { setType(e.target.value); setPage(1); }} aria-label="Category">
          <option value="">All categories</option>
          <option value="number">Numbers</option>
          <option value="proxy">Proxies</option>
          <option value="rdp">RDPs</option>
        </Select>
        <Select value={status} onChange={(e) => { setStatus(e.target.value); setPage(1); }} aria-label="Status">
          <option value="">All statuses</option>
          {Object.entries(ORDER_STATUS_LABEL).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
        </Select>
        <label className={cx("flex h-9 items-center gap-2 rounded border bg-panel px-3 text-[13px]", awaiting ? "border-accent" : "border-line-strong")}>
          <input type="checkbox" checked={awaiting} onChange={(e) => { setAwaiting(e.target.checked); setPage(1); }} className="accent-[#777b63]" />
          Awaiting delivery
        </label>
      </div>
      <Panel padded={false}>
        {list.error && <div className="p-5"><ErrorText>{list.error.message}</ErrorText></div>}
        {list.loading && !list.data ? <Loading /> : list.data?.items.length === 0 ? <EmptyState title="No orders found" /> : list.data && (
          <>
            <Table>
              <thead><tr><Th>Reference</Th><Th>Customer</Th><Th>Item</Th><Th>Status</Th><Th>Payment</Th><Th>Created</Th><Th>Updated</Th><Th className="text-right">Amount</Th><Th /></tr></thead>
              <tbody>
                {list.data.items.map((o) => (
                  <tr key={o.id}>
                    <Td className="font-mono text-xs whitespace-nowrap">{o.reference}<span className="mt-1 block"><ServiceTypeBadge type={o.service_type} /></span></Td>
                    <Td className="text-[13px]">{o.user_email}</Td>
                    <Td className="text-[13px]">
                      <span className={labelClass(o.service_type)}>{o.item_label}</span>
                      <span className="block text-xs text-muted">{o.country}{o.service_type !== "number" && o.service_status && ` · ${o.delivery_set ? "details added" : "no details yet"}`}</span>
                    </Td>
                    <Td><div className="flex flex-col items-start gap-1"><OrderStatusBadge status={o.status} />{o.service_status && o.service_status !== "provisioning" && o.service_status !== o.status && <ServiceStatusBadge status={o.service_status} />}</div></Td>
                    <Td><PaymentStatusBadge status={o.payment_status} /></Td>
                    <Td className="text-[13px] whitespace-nowrap text-muted">{dateTime(o.created_at)}</Td>
                    <Td className="text-[13px] whitespace-nowrap text-muted">{relative(o.status_updated_at)}</Td>
                    <Td className="whitespace-nowrap"><Price usd={o.price_usd} kes={o.price_kes} size="sm" align="right" /></Td>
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
        <Modal wide title={`Order ${selected.reference}`} onClose={() => setSelected(null)}>
          <ManageOrder initial={selected} onChanged={() => list.reload()} />
        </Modal>
      )}
    </Container>
  );
}

export default function AdminOrdersPage() {
  return <Suspense fallback={<Loading />}><OrdersView /></Suspense>;
}
