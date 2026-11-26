"use client";

import { useSearchParams } from "next/navigation";
import { Suspense, useEffect, useRef, useState } from "react";
import { RequireAuth } from "@/components/require-auth";
import { TxStatusBadge } from "@/components/status";
import { Button, ButtonLink, Container, Dl, ErrorText, Loading, Notice, Panel } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { amount, credits, dateTime } from "@/lib/format";
import type { Order, Transaction } from "@/lib/types";

/**
 * Paystack redirects here with ?reference=... . We never trust the redirect itself:
 * the backend verifies the transaction directly with Paystack before crediting the wallet.
 */
function Callback() {
  const params = useSearchParams();
  const reference = params.get("reference") || params.get("trxref") || "";
  const [tx, setTx] = useState<Transaction | null>(null);
  const [error, setError] = useState("");
  const [checking, setChecking] = useState(true);
  const tries = useRef(0);
  const [returnTo, setReturnTo] = useState<string | null>(null);
  const [order, setOrder] = useState<Order | null>(null);

  async function verify() {
    setChecking(true);
    setError("");
    try {
      const t = await api<Transaction>(`/api/payments/paystack/verify/${encodeURIComponent(reference)}`);
      setTx(t);
      if (t.status === "success" && t.order_reference) {
        // Order payments: the backend has already applied the verified funds to the order (or kept them in the wallet).
        setOrder(await api<Order>(`/api/progress/${encodeURIComponent(t.order_reference)}`));
      }
      if (t.status === "pending" && tries.current < 3) {
        tries.current += 1;
        setTimeout(verify, 3000);
        return;
      }
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Could not verify the payment");
    }
    setChecking(false);
  }

  useEffect(() => {
    setReturnTo(sessionStorage.getItem("voxline_return"));
    if (reference) verify();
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
        {checking && !tx && <Loading label="Confirming your payment with Paystack…" />}
        <ErrorText>{error}</ErrorText>
        {tx && (
          <>
            {tx.status === "success" && !tx.order_reference && (
              <Notice tone="ok" title="Credits added">
                {tx.amount_usd ? `${credits(tx.amount_usd)} in credits` : amount(tx.amount, tx.currency)} has been added to your balance.
              </Notice>
            )}
            {tx.status === "success" && tx.order_reference && order && (order.payment_status === "paid" ? (
              <Notice tone="ok" title="Payment confirmed">
                Paystack confirmed your payment of {amount(tx.amount, tx.currency)}. Order {order.reference} ({order.item_label}) is paid and is now being prepared.
              </Notice>
            ) : (
              <Notice tone="warn" title="Payment received, order not completed">
                Paystack confirmed {amount(tx.amount, tx.currency)}, but order {order.reference} could no longer be completed ({order.status_note || order.status}). The full
                amount is in your credits and can be used for a new order.
              </Notice>
            ))}
            {tx.status === "pending" && (
              <Notice tone="warn" title="Payment not confirmed yet">
                {checking ? "Still checking…" : "Paystack hasn’t confirmed this payment. If you completed it, it will be credited automatically once confirmed."}
              </Notice>
            )}
            {(tx.status === "failed" || tx.status === "abandoned") && (
              <Notice tone="bad" title="Payment not completed">{tx.gateway_response || "No credits were added."}</Notice>
            )}
            <div className="mt-4">
              <Dl items={[["Reference", <span key="r" className="font-mono text-xs">{tx.reference}</span>], ...(tx.amount_usd !== null ? [["Credits", credits(tx.amount_usd)] as [string, string]] : []), ["Amount charged", amount(tx.amount, tx.currency)], ["Status", <TxStatusBadge key="s" status={tx.status} />], ["Paid at", dateTime(tx.paid_at)]]} />
            </div>
          </>
        )}
        <div className="mt-5 flex flex-wrap gap-2">
          {tx?.status === "success" && order ? (
            <ButtonLink href={`/progress/${order.reference}`}>View order</ButtonLink>
          ) : tx?.status === "success" && returnTo ? (
            <ButtonLink href={returnTo}>Continue your order</ButtonLink>
          ) : (
            <ButtonLink href="/wallet">Back to credits</ButtonLink>
          )}
          {tx?.status === "pending" && !checking && <Button variant="secondary" onClick={() => { tries.current = 0; verify(); }}>Check again</Button>}
        </div>
      </Panel>
    </Container>
  );
}

export default function CallbackPage() {
  return (
    <RequireAuth>
      <Suspense fallback={<Loading />}>
        <Callback />
      </Suspense>
    </RequireAuth>
  );
}
