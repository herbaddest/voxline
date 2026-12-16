"use client";

import { useSearchParams } from "next/navigation";
import { Suspense, useEffect, useRef, useState } from "react";
import { RequireAuth } from "@/components/require-auth";
import { TxStatusBadge } from "@/components/status";
import { Button, ButtonLink, Container, Dl, ErrorText, Loading, Notice, Panel } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { credits, dateTime, gatewayLabel, kesExact, rateLabel } from "@/lib/format";
import type { Order, Transaction } from "@/lib/types";

/**
 * Status of one payment (opened from Credits → Top-ups → “Check status”). The backend asks Palpluss for the
 * current status while the payment is pending; credits are only ever added by the backend after verification.
 */
function PaymentStatus() {
  const params = useSearchParams();
  const reference = params.get("reference") || "";
  const [tx, setTx] = useState<Transaction | null>(null);
  const [order, setOrder] = useState<Order | null>(null);
  const [error, setError] = useState("");
  const [checking, setChecking] = useState(true);
  const tries = useRef(0);

  async function check() {
    setChecking(true);
    setError("");
    try {
      const t = await api<Transaction>(`/api/payments/palpluss/transactions/${encodeURIComponent(reference)}`);
      setTx(t);
      if (t.status === "success" && t.order_reference) setOrder(await api<Order>(`/api/progress/${encodeURIComponent(t.order_reference)}`));
      if (t.status === "pending" && tries.current < 10) {
        tries.current += 1;
        setTimeout(check, 5000);
        return;
      }
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Could not load the payment");
    }
    setChecking(false);
  }

  useEffect(() => {
    if (reference) check();
    else {
      setError("Missing payment reference.");
      setChecking(false);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [reference]);

  return (
    <Container className="max-w-lg py-12">
      <h1 className="mb-4 text-xl font-semibold">Payment status</h1>
      <Panel>
        {checking && !tx && <Loading label="Checking your payment…" />}
        <ErrorText>{error}</ErrorText>
        {tx && (
          <>
            {tx.status === "success" && !tx.order_reference && (
              <Notice tone="ok" title="Credits added">{tx.amount_usd ? credits(tx.amount_usd) : kesExact(tx.amount)} in credits was added to your balance.</Notice>
            )}
            {tx.status === "success" && tx.order_reference && order && (order.payment_status === "paid" ? (
              <Notice tone="ok" title="Payment confirmed">Order {order.reference} ({order.item_label}) is paid. Follow it on the Progress page.</Notice>
            ) : (
              <Notice tone="warn" title="Payment received, order not completed">
                M-Pesa confirmed {kesExact(tx.amount)}, but order {order.reference} could no longer be completed ({order.status_note || order.status}). The full amount
                is in your credits and can be used for a new order.
              </Notice>
            ))}
            {tx.status === "pending" && (
              <Notice tone="warn" title="Waiting for M-Pesa">
                {checking ? "Still checking…" : "M-Pesa hasn’t confirmed this payment yet. If you entered your PIN, it will be credited automatically once confirmed."}
              </Notice>
            )}
            {(tx.status === "failed" || tx.status === "cancelled" || tx.status === "abandoned") && (
              <Notice tone="bad" title="Payment not completed">{tx.gateway_response || "No credits were added."}</Notice>
            )}
            <div className="mt-4">
              <Dl
                items={[
                  ["Reference", <span key="r" className="font-mono text-xs">{tx.reference}</span>],
                  ["Paid with", `${gatewayLabel(tx.gateway)}${tx.phone_masked ? ` · ${tx.phone_masked}` : ""}`],
                  ...(tx.amount_usd !== null ? [["Credits", credits(tx.amount_usd)] as [string, string]] : []),
                  ["Amount", kesExact(tx.amount)],
                  ...(tx.fx_rate ? [["Rate used", rateLabel(tx.fx_rate)] as [string, string]] : []),
                  ...(tx.mpesa_receipt ? [["M-Pesa receipt", <span key="m" className="font-mono text-xs">{tx.mpesa_receipt}</span>] as [string, React.ReactNode]] : []),
                  ["Status", <TxStatusBadge key="s" status={tx.status} />],
                  ["Paid at", dateTime(tx.paid_at)],
                ]}
              />
            </div>
          </>
        )}
        <div className="mt-5 flex flex-wrap gap-2">
          {tx?.order_reference ? <ButtonLink href={`/progress/${tx.order_reference}`}>View order</ButtonLink> : <ButtonLink href="/wallet">Back to credits</ButtonLink>}
          {tx?.status === "pending" && !checking && <Button variant="secondary" onClick={() => { tries.current = 0; check(); }}>Check again</Button>}
        </div>
      </Panel>
    </Container>
  );
}

export default function PaymentStatusPage() {
  return (
    <RequireAuth>
      <Suspense fallback={<Loading />}>
        <PaymentStatus />
      </Suspense>
    </RequireAuth>
  );
}
