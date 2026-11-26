"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { use, useState } from "react";
import { RequireAuth } from "@/components/require-auth";
import { Button, ButtonLink, Container, Dl, ErrorText, IsoTag, Loading, Notice, PageHeader, Panel } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { NUMBER_TYPE_LABEL, money, period, prettyNumber } from "@/lib/format";
import { useApi } from "@/lib/use-api";
import type { Order, PhoneNumber, Wallet } from "@/lib/types";

function Checkout({ id }: { id: string }) {
  const router = useRouter();
  const num = useApi<PhoneNumber>(`/api/numbers/${id}`);
  const wallet = useApi<Wallet>("/api/wallet");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  if (num.loading || wallet.loading) return <Loading />;
  if (num.error) {
    return (
      <Container className="py-8">
        <ErrorText>{num.error.status === 404 ? "This number is no longer listed." : num.error.message}</ErrorText>
        <ButtonLink href="/numbers" variant="secondary" className="mt-4">Back to numbers</ButtonLink>
      </Container>
    );
  }
  const n = num.data!;
  const w = wallet.data;
  const enough = !!w && w.balance >= n.price && w.currency === n.currency;
  const shortfall = w ? Math.max(0, n.price - w.balance) : n.price;

  async function placeOrder(payNow: boolean) {
    setError("");
    setBusy(true);
    try {
      const order = await api<Order>("/api/orders", { method: "POST", body: { phone_number_id: n.id, pay_now: payNow } });
      router.push(`/progress/${order.reference}`);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Could not place the order.");
      setBusy(false);
      num.reload();
    }
  }

  return (
    <Container className="max-w-3xl py-8">
      <Link href={`/numbers/${n.id}`} className="text-[13px] text-muted hover:text-ink">← Back to number</Link>
      <div className="mt-3">
        <PageHeader title="Checkout" description="Review your order. Payment is taken from your Voxline wallet." />
      </div>
      <div className="grid gap-6 md:grid-cols-[1fr_280px]">
        <Panel>
          <p className="text-[13px] font-medium text-muted">Order summary</p>
          <div className="mt-3 flex items-center gap-2">
            <IsoTag iso={n.country.iso_code} />
            <span className="font-mono text-lg font-medium tabular">{prettyNumber(n.number, n.country.dial_code)}</span>
          </div>
          <div className="mt-4">
            <Dl
              items={[
                ["Country", n.country.name],
                ["Type", NUMBER_TYPE_LABEL[n.number_type]],
                ["Billing", n.billing_period_days ? `${n.billing_period_days} days from activation` : "No expiry"],
                ["Price", <span key="p" className="font-medium tabular">{money(n.price, n.currency)} <span className="font-normal text-muted">{period(n.billing_period_days)}</span></span>],
              ]}
            />
          </div>
          <Notice tone="neutral" className="mt-4">
            After payment, the order moves to processing while the number is activated. SMS and call features are enabled only once the
            number is connected to the telecom network.
          </Notice>
        </Panel>

        <Panel className="h-fit">
          <p className="text-[13px] text-muted">Wallet balance</p>
          <p className="mt-1 text-lg font-semibold tabular">{w ? money(w.balance, w.currency) : "—"}</p>
          <div className="mt-4 space-y-2 border-t border-line pt-4 text-sm">
            <div className="flex justify-between"><span className="text-muted">Total</span><span className="font-medium tabular">{money(n.price, n.currency)}</span></div>
            {!enough && <div className="flex justify-between text-bad"><span>Shortfall</span><span className="tabular">{money(shortfall, n.currency)}</span></div>}
          </div>
          <div className="mt-5 space-y-2">
            {n.status !== "available" ? (
              <Notice tone="warn">This number was just reserved by someone else.</Notice>
            ) : enough ? (
              <Button className="w-full" loading={busy} onClick={() => placeOrder(true)}>
                Pay {money(n.price, n.currency)} from wallet
              </Button>
            ) : (
              <>
                <ButtonLink href={`/wallet?amount=${Math.ceil(shortfall / 100)}&return=/checkout/${n.id}`} className="w-full">
                  Add funds to wallet
                </ButtonLink>
                <Button variant="secondary" className="w-full" loading={busy} onClick={() => placeOrder(false)}>
                  Reserve number, pay later
                </Button>
                <p className="text-xs text-muted">A reservation holds the number for 30 minutes while you add funds.</p>
              </>
            )}
            <ErrorText>{error}</ErrorText>
          </div>
        </Panel>
      </div>
    </Container>
  );
}

export default function CheckoutPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  return (
    <RequireAuth>
      <Checkout id={id} />
    </RequireAuth>
  );
}
