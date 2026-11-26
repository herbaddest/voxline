"use client";

import Link from "next/link";
import { use, useEffect, useState } from "react";
import { RequireAuth } from "@/components/require-auth";
import { OrderStatusBadge, PaymentStatusBadge, ProgressSteps, Timeline } from "@/components/status";
import { Button, ButtonLink, Container, Dl, ErrorText, IsoTag, Loading, Notice, Panel, PanelHeader } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { dateTime, money } from "@/lib/format";
import { useApi } from "@/lib/use-api";
import type { Order, Wallet } from "@/lib/types";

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

  async function act(kind: "pay" | "cancel") {
    if (kind === "cancel" && !confirm("Cancel this order and release the number?")) return;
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
  const insufficient = wallet.data && wallet.data.balance < o.amount;

  return (
    <Container className="max-w-4xl py-8">
      <Link href="/progress" className="text-[13px] text-muted hover:text-ink">← All orders</Link>
      <div className="mt-3 mb-6 flex flex-wrap items-center gap-2">
        <h1 className="text-xl font-semibold">Order {o.reference}</h1>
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
                The number is reserved for you for another <Countdown until={o.reserved_until} />. Pay from your wallet to confirm the order.
              </Notice>
            )}
            {o.status === "active" && (
              <Notice tone="ok" className="mt-4" title="Your number is active">
                It is now listed under <Link href="/my-numbers" className="underline">My Numbers</Link>.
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
              <span className="font-mono font-medium tabular">{o.number}</span>
            </div>
            <Dl
              items={[
                ["Country", o.country],
                ["Amount", <span key="a" className="tabular">{money(o.amount, o.currency)}</span>],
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
              <p className="mt-0.5 font-semibold tabular">{wallet.data ? money(wallet.data.balance, wallet.data.currency) : "—"}</p>
              <div className="mt-4 space-y-2">
                {insufficient ? (
                  <ButtonLink href={`/wallet?amount=${Math.ceil((o.amount - (wallet.data?.balance || 0)) / 100)}&return=/progress/${o.reference}`} className="w-full">
                    Add funds
                  </ButtonLink>
                ) : (
                  <Button className="w-full" loading={busy === "pay"} onClick={() => act("pay")}>
                    Pay {money(o.amount, o.currency)}
                  </Button>
                )}
                <Button variant="danger" className="w-full" loading={busy === "cancel"} onClick={() => act("cancel")}>
                  Cancel order
                </Button>
                <ErrorText>{actionError}</ErrorText>
              </div>
            </Panel>
          )}
          {(o.status === "payment_confirmed" || o.status === "processing") && (
            <p className="text-[13px] leading-relaxed text-muted">
              Paid orders are activated by our team. If an order cannot be fulfilled, the full amount is returned to your wallet automatically.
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
