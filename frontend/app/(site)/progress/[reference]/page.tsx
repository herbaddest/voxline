"use client";

import Link from "next/link";
import { use, useEffect, useState } from "react";
import { RequireAuth } from "@/components/require-auth";
import { OrderStatusBadge, PaymentStatusBadge, ProgressSteps, ServiceTypeBadge, Timeline } from "@/components/status";
import { Button, ButtonLink, Container, Dl, ErrorText, IsoTag, Loading, Notice, Panel, PanelHeader } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { DELIVERY_LABEL, dateTime, kes, modeText, rateLabel, usd } from "@/lib/format";
import { Price } from "@/components/price";
import { useApi } from "@/lib/use-api";
import { SERVICE_NOUN, labelClass, serviceHref } from "@/lib/services";
import type { DepositInit, Order, PaymentConfig, Wallet } from "@/lib/types";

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
  const payments = useApi<PaymentConfig>("/api/payments/config");
  const telecom = useApi<{ configured: boolean }>("/api/telecom/status");
  const [busy, setBusy] = useState<"" | "pay" | "cancel" | "paystack">("");
  const [actionError, setActionError] = useState("");

  useEffect(() => {
    // Set by checkout when the order was created but a payment step failed.
    const msg = new URLSearchParams(window.location.search).get("payment_error");
    if (msg) setActionError(msg);
  }, []);

  async function payWithPaystack() {
    setBusy("paystack");
    setActionError("");
    try {
      const init = await api<DepositInit>(`/api/orders/${reference}/paystack`, { method: "POST" });
      window.location.href = init.authorization_url; // the backend marks the order paid only after verifying with Paystack
    } catch (e) {
      setActionError(e instanceof ApiError ? e.message : "Could not start the Paystack payment");
      setBusy("");
    }
  }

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
  const insufficient = wallet.data && wallet.data.balance < o.amount;

  return (
    <Container className="max-w-4xl py-8">
      <Link href="/progress" className="text-[13px] text-muted hover:text-ink">← All orders</Link>
      <div className="mt-3 mb-6 flex flex-wrap items-center gap-2">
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
                The {noun} is reserved for you for another <Countdown until={o.reserved_until} />. Pay from your wallet to confirm the order.
              </Notice>
            )}
            {o.status === "active" && o.number_mode === "activation" && o.activation_expires_at && (
              <Notice tone="ok" className="mt-4" title={`Waiting for your ${o.number_service_name ?? ""} code`}>
                Use <span className="font-mono">{o.assigned_number}</span> now. The number is held for another{" "}
                <Countdown until={o.activation_expires_at} />; if no code arrives in that time, the payment is refunded to your wallet.
                {telecom.data && !telecom.data.configured && (
                  <span className="mt-1 block text-warn">
                    No telecom provider is connected yet, so a code cannot arrive. This order will be refunded when the window ends.
                  </span>
                )}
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
                ["Fees", <span key="f" className="tabular">{o.fee_amount ? kes(o.fee_amount) : "None"}</span>],
                ["Amount charged", <span key="a" className="font-medium tabular">{kes(o.amount)}</span>],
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
              <p className="text-[13px] text-muted">Wallet balance</p>
              <p className="mt-0.5 font-semibold tabular">{wallet.data ? kes(wallet.data.balance) : "—"}</p>
              <p className="mt-3 text-[13px] text-muted">
                Amount due <span className="font-medium text-ink tabular">{kes(o.amount)}</span>
                <span className="block text-xs">≈ {usd(o.price_usd)} (reference). You are charged in KES.</span>
              </p>
              <div className="mt-4 space-y-2">
                {insufficient ? (
                  !payments.data?.configured && (
                    <ButtonLink href={`/wallet?amount=${Math.ceil((o.amount - (wallet.data?.balance || 0)) / 100)}&return=/progress/${o.reference}`} className="w-full">
                      Add funds
                    </ButtonLink>
                  )
                ) : (
                  <Button className="w-full" loading={busy === "pay"} disabled={!!busy} onClick={() => act("pay")}>
                    Pay {kes(o.amount)} from wallet
                  </Button>
                )}
                {payments.data?.configured && (
                  <Button variant={insufficient ? "primary" : "secondary"} className="w-full" loading={busy === "paystack"} disabled={!!busy} onClick={payWithPaystack}>
                    Pay {kes(o.amount)} with Paystack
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
              amount is returned to your wallet automatically.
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
