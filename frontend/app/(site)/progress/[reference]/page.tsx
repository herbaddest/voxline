"use client";

import Link from "next/link";
import { use, useEffect, useState } from "react";
import { RequireAuth } from "@/components/require-auth";
import { OrderStatusBadge, PaymentStatusBadge, ProgressSteps, ServiceTypeBadge, Timeline } from "@/components/status";
import { Button, ButtonLink, Container, Dl, ErrorText, IsoTag, Loading, Notice, Panel, PanelHeader } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { DELIVERY_LABEL, amount, credits, dateTime, kes, kesExact, modeText, rateLabel } from "@/lib/format";
import { MpesaPay } from "@/components/payments/mpesa-pay";
import { Price } from "@/components/price";
import { useApi } from "@/lib/use-api";
import { SERVICE_NOUN, labelClass, serviceHref } from "@/lib/services";
import type { Order, Transaction, Wallet } from "@/lib/types";

function Countdown({ until }: { until: string }) {
  const [now, setNow] = useState(Date.now());
  useEffect(() => {
    const t = setInterval(() => setNow(Date.now()), 15000);
    return () => clearInterval(t);
  }, []);
  const mins = Math.max(0, Math.round((new Date(until).getTime() - now) / 60000));
  return <>{mins} minute{mins === 1 ? "" : "s"}</>;
}

function OrderDetail({ reference }: { reference: string }) {
  const { data: o, error, loading, setData } = useApi<Order>(`/api/progress/${reference}`);
  const wallet = useApi<Wallet>("/api/wallet");
  const [busy, setBusy] = useState<"" | "pay" | "cancel">("");
  const [actionError, setActionError] = useState("");

  useEffect(() => {
    // Set by checkout when the order was created but a payment step failed.
    const msg = new URLSearchParams(window.location.search).get("payment_error");
    if (msg) setActionError(msg);
  }, []);

  async function act(kind: "pay" | "cancel") {
    if (kind === "cancel" && !confirm("Cancel this order and release the reservation?")) return;
    setBusy(kind);
    setActionError("");
    try {
      setData(await api<Order>(`/api/orders/${reference}/${kind}`, { method: "POST" }));
      wallet.reload();
    } catch (e) {
      setActionError(e instanceof ApiError ? e.message : "Action failed");
    } finally {
      setBusy("");
    }
  }

  if (loading) return <Loading />;
  if (error || !o)
    return (
      <Container className="py-8">
        <ErrorText>{error?.status === 404 ? "Order not found." : error?.message}</ErrorText>
      </Container>
    );

  const halted = o.status === "failed" || o.status === "cancelled";
  const noun = SERVICE_NOUN[o.service_type];
  // Numbers are listed while assigned; proxies/RDPs stay listed after payment unless refunded before delivery.
  const visible = o.service_type === "number" ? o.status === "active" : o.status !== "pending" && !(halted && o.payment_status !== "paid");
  const href = visible ? serviceHref(o) : null;
  const due = o.currency === "USD" ? o.amount : o.price_usd;   // orders placed before credits were in KES
  const insufficient = wallet.data && wallet.data.balance < due;

  return (
    <Container className="max-w-4xl py-8">
      <div className="mb-6 flex flex-wrap items-center gap-2">
        <h1 className="text-xl font-semibold">Order {o.reference}</h1>
        <ServiceTypeBadge type={o.service_type} />
        <OrderStatusBadge status={o.status} />
      </div>

      <div className="grid gap-6 md:grid-cols-[1fr_300px]">
        <div className="space-y-6">
          <Panel>
            <ProgressSteps status={o.status} />
            {halted && (
              <Notice tone={o.status === "failed" ? "bad" : "neutral"} className="mt-4" title={o.status === "failed" ? "This order failed" : "This order was cancelled"}>
                {o.status_note || "No further action will be taken."}
              </Notice>
            )}
            {o.status === "pending" && o.reserved_until && (
              <Notice tone="warn" className="mt-4" title="Awaiting payment">
                The {noun} is reserved for you for another <Countdown until={o.reserved_until} />. Pay with credits or M-Pesa to confirm the order.
              </Notice>
            )}
            {o.status === "active" && o.number_mode === "activation" && o.activation_expires_at && (
              <Notice tone="ok" className="mt-4" title={`Waiting for your ${o.number_service_name ?? ""} code`}>
                Use <span className="font-mono">{o.assigned_number}</span> now. The number is held for another{" "}
                <Countdown until={o.activation_expires_at} />; if no code arrives in that time, your credits are refunded.
              </Notice>
            )}
            {o.status === "active" && o.number_mode !== "activation" && (
              <Notice tone="ok" className="mt-4" title={`Your ${noun} is active`}>
                {o.service_type === "number" ? "It" : "Its access details are"} now available in{" "}
                <Link href={href || "/my-services"} className="underline">My Services</Link>.
              </Notice>
            )}
          </Panel>

          <Panel padded={false}>
            <PanelHeader title="Status history" />
            <div className="p-5">
              <Timeline events={o.events} />
            </div>
          </Panel>
        </div>

        <div className="space-y-6">
          <Panel>
            <div className="mb-2 flex items-center gap-2">
              <IsoTag iso={o.country_iso} />
              <span className={`font-medium ${labelClass(o.service_type)}`}>{o.item_label}</span>
            </div>
            {o.item_detail && <p className="mb-2 text-[13px] text-muted">{o.item_detail}</p>}
            <Dl
              items={[
                ["Country", o.country],
                ...(o.service_type === "number" && o.number_mode
                  ? ([
                      ["Number", o.assigned_number ? <span key="n" className="font-mono text-[13px]">{o.assigned_number}</span> : <span key="n" className="text-[13px] text-muted">Shown after payment</span>],
                      ["Use", modeText(o.number_mode, o.billing_period_days)],
                      ["Code by", o.delivery_method ? DELIVERY_LABEL[o.delivery_method] : "SMS"],
                    ] as [string, React.ReactNode][])
                  : []),
                ["Reference", <span key="r" className="font-mono text-[13px]">{o.reference}</span>],
                ["Price", <Price key="p" usd={o.price_usd} kes={o.price_kes} size="sm" align="right" />],
                ...(o.fee_amount ? ([["Fees", <span key="f" className="tabular">{kes(o.fee_amount)}</span>]] as [string, React.ReactNode][]) : []),
                [o.currency === "USD" ? "Credits used" : "Amount charged", <span key="a" className="font-medium tabular">{amount(o.amount, o.currency)}</span>],
                ["Exchange rate", <span key="x" className="text-[13px] text-muted tabular">{rateLabel(o.fx_rate)}</span>],
                ["Payment", <PaymentStatusBadge key="p" status={o.payment_status} />],
                ["Ordered", dateTime(o.created_at)],
                ["Paid", dateTime(o.paid_at)],
                ["Last update", dateTime(o.status_updated_at)],
              ]}
            />
          </Panel>

          {o.status === "pending" && (
            <Panel>
              <p className="text-[13px] text-muted">Your credits</p>
              <p className="mt-0.5 font-semibold tabular">{wallet.data ? credits(wallet.data.balance) : "—"}</p>
              <p className="mt-3 text-[13px] text-muted">
                Price <span className="font-medium text-ink tabular">{credits(due)}</span>
                <span className="block text-xs">≈ {kes(o.price_kes)}</span>
              </p>
              <div className="mt-4 space-y-2">
                {insufficient ? (
                  <>
                    {o.mpesa_total ? (
                      <div className="rounded border border-line px-3 py-3">
                        <div className="mb-2 flex items-baseline justify-between gap-3 text-sm">
                          <span className="font-medium">Pay by M-Pesa</span>
                          <span className="font-semibold tabular">{kesExact(o.mpesa_total)}</span>
                        </div>
                        <MpesaPay
                          amount={o.mpesa_total}
                          start={(phone) => api<Transaction>("/api/payments/palpluss/stk/order", { method: "POST", body: { order_reference: o.reference, phone } })}
                          onSuccess={async () => { setData(await api<Order>(`/api/progress/${reference}`)); wallet.reload(); }}
                          note="The order is confirmed only after M-Pesa confirms the payment."
                        />
                      </div>
                    ) : null}
                    <ButtonLink href={`/wallet?need=${due - (wallet.data?.balance || 0)}&return=/progress/${o.reference}`} variant={o.mpesa_total ? "secondary" : "primary"} className="w-full">
                      Top up credits
                    </ButtonLink>
                  </>
                ) : (
                  <Button className="w-full" loading={busy === "pay"} disabled={!!busy} onClick={() => act("pay")}>
                    Pay {credits(due)} with credits
                  </Button>
                )}
                <Button variant="danger" className="w-full" loading={busy === "cancel"} onClick={() => act("cancel")}>
                  Cancel order
                </Button>
                <ErrorText>{actionError}</ErrorText>
              </div>
            </Panel>
          )}
          {href && (
            <ButtonLink href={href} variant="secondary" className="w-full">View in My Services</ButtonLink>
          )}
          {(o.status === "payment_confirmed" || o.status === "processing") && (
            <p className="text-[13px] leading-relaxed text-muted">
              Paid orders are {o.service_type === "number" ? "activated" : "set up and delivered"} by our team. If an order cannot be fulfilled, the full
              amount is returned to your credits automatically.
            </p>
          )}
        </div>
      </div>
    </Container>
  );
}

export default function OrderPage({ params }: { params: Promise<{ reference: string }> }) {
  const { reference } = use(params);
  return (
    <RequireAuth>
      <OrderDetail reference={reference} />
    </RequireAuth>
  );
}
