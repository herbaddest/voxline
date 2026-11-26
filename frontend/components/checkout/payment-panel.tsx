"use client";

import { useRouter } from "next/navigation";
import { useState, type ReactNode } from "react";
import { Button, ButtonLink, ErrorText, Notice, Panel } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { credits, kes, rateLabel } from "@/lib/format";
import { useApi } from "@/lib/use-api";
import type { Order, Quote, Wallet } from "@/lib/types";

function Row({ label, children }: { label: ReactNode; children: ReactNode }) {
  return (
    <div className="flex items-start justify-between gap-3">
      <span className="text-muted">{label}</span>
      <span className="text-right tabular">{children}</span>
    </div>
  );
}

/** Where to go once an order is placed: a paid number opens straight away; everything else follows Progress. */
export function afterOrderPath(o: Order): string {
  if (o.service_type === "number" && o.status === "active" && o.service_id) return `/my-services/numbers/${o.service_id}`;
  return `/progress/${o.reference}`;
}

/**
 * Right-hand checkout panel shared by every product. Orders are paid with credits only (1 credit = $1);
 * credits are bought in packs on the Credits page. `orderBody` is sent to POST /api/orders as-is.
 */
export function PaymentPanel({
  quote: q,
  name,
  serviceLabel,
  available,
  unavailable,
  reserveLabel,
  orderBody,
  returnPath,
  onFailed,
  disabledReason,
  payLabel,
}: {
  quote: Quote;
  name: ReactNode;
  serviceLabel: string;
  available: boolean;
  unavailable: string;
  reserveLabel: string;
  orderBody: Record<string, unknown>;
  returnPath: string;
  onFailed?: () => void;
  disabledReason?: string;
  payLabel?: string;
}) {
  const router = useRouter();
  const wallet = useApi<Wallet>("/api/wallet");
  const [busy, setBusy] = useState<"" | "pay" | "reserve">("");
  const [error, setError] = useState("");

  const w = wallet.data;
  const enough = !!w && w.balance >= q.total;
  const shortfall = w ? Math.max(0, q.total - w.balance) : q.total;

  async function placeOrder(mode: "pay" | "reserve") {
    setError("");
    setBusy(mode);
    let order: Order | null = null;
    try {
      order = await api<Order>("/api/orders", { method: "POST", body: { ...orderBody, pay_now: mode === "pay" } });
      router.push(afterOrderPath(order));
    } catch (e) {
      const msg = e instanceof ApiError ? e.message : "Could not place the order.";
      if (order) {
        router.push(`/progress/${order.reference}?payment_error=${encodeURIComponent(msg)}`);
        return;
      }
      setError(msg);
      setBusy("");
      onFailed?.();
    }
  }

  return (
    <Panel className="h-fit">
      <p className="text-[13px] font-medium text-muted">Payment</p>
      <div className="mt-3 space-y-2.5 text-sm">
        <Row label="Product">{name}</Row>
        <Row label="Service">{serviceLabel}</Row>
      </div>
      <div className="mt-3 border-t border-line pt-3">
        <div className="flex items-end justify-between gap-3">
          <span className="text-sm font-medium">Price</span>
          <span className="text-right">
            <span className="block text-xl font-semibold tabular">{credits(q.total)}</span>
            <span className="block text-xs text-muted tabular">≈ {kes(q.price_kes)} · {rateLabel(q.fx_rate)}</span>
          </span>
        </div>
        <p className="mt-2 text-xs leading-relaxed text-muted">Paid from your credits (1 credit = $1). No fees at checkout.</p>
      </div>

      <div className="mt-4 rounded border border-line bg-[#fbfaf8] px-3 py-2.5 text-sm">
        <Row label="Your credits">{w ? credits(w.balance) : "—"}</Row>
        {w && (
          <div className="mt-1.5">
            {enough ? (
              <Row label="After this order">{credits(w.balance - q.total)}</Row>
            ) : (
              <Row label={<span className="text-bad">You need</span>}>
                <span className="text-bad">{credits(shortfall)} more</span>
              </Row>
            )}
          </div>
        )}
      </div>

      <div className="mt-4 space-y-2">
        {disabledReason ? (
          <Notice tone="warn">{disabledReason}</Notice>
        ) : !available ? (
          <Notice tone="warn">{unavailable}</Notice>
        ) : enough ? (
          <Button className="w-full" loading={busy === "pay"} disabled={!!busy} onClick={() => placeOrder("pay")}>
            {payLabel ?? `Pay ${credits(q.total)} with credits`}
          </Button>
        ) : (
          <>
            <ButtonLink href={`/wallet?need=${shortfall}&return=${encodeURIComponent(returnPath)}`} className="w-full">
              Top up credits
            </ButtonLink>
            <Button variant="secondary" className="w-full" loading={busy === "reserve"} disabled={!!busy || !w} onClick={() => placeOrder("reserve")}>
              {reserveLabel}
            </Button>
            <p className="text-xs text-muted">After topping up you come back here. A reservation holds the item for 30 minutes.</p>
          </>
        )}
        <ErrorText>{error}</ErrorText>
      </div>
    </Panel>
  );
}
