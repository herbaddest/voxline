"use client";

import { useRouter } from "next/navigation";
import { useState, type ReactNode } from "react";
import { Button, ButtonLink, ErrorText, Notice, Panel } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { kes, rateLabel, usd } from "@/lib/format";
import { useApi } from "@/lib/use-api";
import type { DepositInit, Order, PaymentConfig, Quote, Wallet } from "@/lib/types";

function Row({ label, children }: { label: ReactNode; children: ReactNode }) {
  return (
    <div className="flex items-start justify-between gap-3">
      <span className="text-muted">{label}</span>
      <span className="text-right tabular">{children}</span>
    </div>
  );
}

/**
 * Right-hand checkout panel shared by every product: USD reference, KES price, fees, the KES amount charged,
 * wallet balance and the pay / reserve actions. `orderBody` is sent to POST /api/orders as-is.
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
}) {
  const router = useRouter();
  const wallet = useApi<Wallet>("/api/wallet");
  const payments = useApi<PaymentConfig>("/api/payments/config");
  const [busy, setBusy] = useState<"" | "wallet" | "paystack" | "reserve">("");
  const [error, setError] = useState("");

  const w = wallet.data;
  const paystackOn = !!payments.data?.configured;
  const enough = !!w && w.balance >= q.total && w.currency === q.currency;
  const shortfall = w ? Math.max(0, q.total - w.balance) : q.total;

  async function placeOrder(mode: "wallet" | "paystack" | "reserve") {
    setError("");
    setBusy(mode);
    let order: Order | null = null;
    try {
      order = await api<Order>("/api/orders", { method: "POST", body: { ...orderBody, pay_now: mode === "wallet" } });
      if (mode === "paystack") {
        // The order is reserved (unpaid). Paystack charges its KES total; the backend marks it paid only after verifying the payment.
        const init = await api<DepositInit>(`/api/orders/${order.reference}/paystack`, { method: "POST" });
        window.location.href = init.authorization_url;
        return;
      }
      router.push(`/progress/${order.reference}`);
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

  const feeLabel = q.fee_amount === 0 ? "None" : kes(q.fee_amount);
  const feeHint = [q.fee_percent ? `${q.fee_percent}%` : "", q.fee_fixed ? `${kes(q.fee_fixed)} fixed` : ""].filter(Boolean).join(" + ");

  return (
    <Panel className="h-fit">
      <p className="text-[13px] font-medium text-muted">Payment</p>
      <div className="mt-3 space-y-2.5 text-sm">
        <Row label="Product">{name}</Row>
        <Row label="Service">{serviceLabel}</Row>
        <Row label="Price (USD)">{usd(q.price_usd)}</Row>
        <Row label="KES equivalent">
          {kes(q.price_kes)}
          <span className="block text-[11px] font-normal text-muted">{rateLabel(q.fx_rate)}</span>
        </Row>
        <Row label="Fees">
          {feeLabel}
          {feeHint && <span className="block text-[11px] text-muted">{feeHint}</span>}
        </Row>
      </div>
      <div className="mt-3 border-t border-line pt-3">
        <div className="flex items-end justify-between gap-3">
          <span className="text-sm font-medium">Amount charged</span>
          <span className="text-right">
            <span className="block text-xl font-semibold tabular">{kes(q.total)}</span>
            <span className="block text-xs text-muted tabular">≈ {usd(q.price_usd)} (reference)</span>
          </span>
        </div>
        <p className="mt-2 text-xs leading-relaxed text-muted">
          This KES amount is what is charged to your wallet or through Paystack. The USD figure is an equivalent for reference only.
        </p>
      </div>

      <div className="mt-4 rounded border border-line bg-[#fbfaf8] px-3 py-2.5 text-sm">
        <Row label="Wallet balance">{w ? kes(w.balance) : "—"}</Row>
        {!enough && (
          <div className="mt-1.5">
            <Row label={<span className="text-bad">Shortfall</span>}>
              <span className="text-bad">{kes(shortfall)}</span>
            </Row>
          </div>
        )}
      </div>

      <div className="mt-4 space-y-2">
        {disabledReason ? (
          <Notice tone="warn">{disabledReason}</Notice>
        ) : !available ? (
          <Notice tone="warn">{unavailable}</Notice>
        ) : (
          <>
            {enough && (
              <Button className="w-full" loading={busy === "wallet"} disabled={!!busy} onClick={() => placeOrder("wallet")}>
                Pay {kes(q.total)} from wallet
              </Button>
            )}
            {paystackOn ? (
              <Button variant={enough ? "secondary" : "primary"} className="w-full" loading={busy === "paystack"} disabled={!!busy} onClick={() => placeOrder("paystack")}>
                Pay {kes(q.total)} with Paystack
              </Button>
            ) : (
              !enough && (
                <Notice tone="neutral">
                  Card and M-Pesa payments through Paystack are not enabled on this server yet, so the order can only be paid from wallet balance.
                </Notice>
              )
            )}
            {!enough && (
              <>
                {paystackOn && (
                  <ButtonLink href={`/wallet?amount=${Math.ceil(shortfall / 100)}&return=${encodeURIComponent(returnPath)}`} variant="secondary" className="w-full">
                    Add funds to wallet instead
                  </ButtonLink>
                )}
                <Button variant="secondary" className="w-full" loading={busy === "reserve"} disabled={!!busy} onClick={() => placeOrder("reserve")}>
                  {reserveLabel}
                </Button>
                <p className="text-xs text-muted">A reservation holds it for 30 minutes.</p>
              </>
            )}
          </>
        )}
        <ErrorText>{error}</ErrorText>
      </div>
    </Panel>
  );
}
