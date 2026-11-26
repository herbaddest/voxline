"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { use, useState, type ReactNode } from "react";
import { RequireAuth } from "@/components/require-auth";
import { ServiceTypeBadge } from "@/components/status";
import { Button, ButtonLink, Container, Dl, ErrorText, IsoTag, Loading, Notice, PageHeader, Panel } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import {
  AUTH_LABEL, IP_TYPE_LABEL, NUMBER_TYPE_LABEL, PROTOCOL_LABEL, ROTATION_LABEL, duration, gb, kes, period, prettyNumber, rateLabel, usd,
} from "@/lib/format";
import { useApi } from "@/lib/use-api";
import type { DepositInit, Order, PaymentConfig, PhoneNumber, ProxyProduct, Quote, RDPPlan, ServiceType, Wallet } from "@/lib/types";

type Item = PhoneNumber | ProxyProduct | RDPPlan;

const SOURCES: Record<ServiceType, { api: string; back: string; backLabel: string; noun: string }> = {
  number: { api: "/api/numbers", back: "/numbers", backLabel: "numbers", noun: "number" },
  proxy: { api: "/api/proxies", back: "/proxies", backLabel: "proxies", noun: "proxy" },
  rdp: { api: "/api/rdps", back: "/rdps", backLabel: "RDP plans", noun: "server" },
};

/** Normalises the three catalogue item shapes into one checkout summary. */
function summarise(type: ServiceType, item: Item) {
  if (type === "number") {
    const n = item as PhoneNumber;
    return {
      title: <span className="font-mono text-lg font-medium tabular">{prettyNumber(n.number, n.country.dial_code)}</span>,
      name: prettyNumber(n.number, n.country.dial_code),
      available: n.status === "available",
      unavailable: "This number was just reserved by someone else.",
      priceSuffix: period(n.billing_period_days),
      specs: [
        ["Country", n.country.name],
        ["Type", NUMBER_TYPE_LABEL[n.number_type]],
        ["Billing", n.billing_period_days ? `${n.billing_period_days} days from activation` : "No expiry"],
      ] as [string, ReactNode][],
      notice: "After payment, the order moves to processing while the number is activated. SMS and call features are enabled only once the number is connected to the telecom network.",
      reserveLabel: "Reserve number, pay later",
    };
  }
  if (type === "proxy") {
    const p = item as ProxyProduct;
    return {
      title: <span className="text-lg font-medium">{p.name}</span>,
      name: p.name,
      available: p.in_stock,
      unavailable: "This product just sold out.",
      priceSuffix: `for ${duration(p.duration_days)}`,
      specs: [
        ["Location", [p.city, p.country.name].filter(Boolean).join(", ")],
        ["Protocol", PROTOCOL_LABEL[p.protocol]],
        ["IP type", IP_TYPE_LABEL[p.ip_type]],
        ["Rotation", ROTATION_LABEL[p.rotation]],
        ["Authentication", AUTH_LABEL[p.auth_method]],
        ["Bandwidth", gb(p.bandwidth_gb)],
        ["Period", `${duration(p.duration_days)} from delivery`],
      ] as [string, ReactNode][],
      notice: "After payment our team prepares your proxy. Host, port and login appear in My Services once it is active; they are visible only to you.",
      reserveLabel: "Reserve, pay later",
    };
  }
  const r = item as RDPPlan;
  return {
    title: <span className="text-lg font-medium">{r.name}</span>,
    name: r.name,
    available: r.in_stock,
    unavailable: "This plan just sold out.",
    priceSuffix: `for ${duration(r.duration_days)}`,
    specs: [
      ["Location", [r.location, r.country.name].filter(Boolean).join(", ")],
      ["Operating system", r.os_name],
      ["CPU", `${r.cpu_cores} vCPU`],
      ["RAM", `${r.ram_gb} GB`],
      ["Storage", `${r.storage_gb} GB ${r.storage_type}`],
      ["Bandwidth", gb(r.bandwidth_gb)],
      ["Access", r.admin_access ? "Full administrator" : "Standard user"],
      ["Period", `${duration(r.duration_days)} from delivery`],
    ] as [string, ReactNode][],
    notice: "After payment our team sets up your server. The login appears in My Services once it is active and is shown only to you.",
    reserveLabel: "Reserve, pay later",
  };
}

const SERVICE_LABEL: Record<ServiceType, string> = { number: "Virtual number", proxy: "Proxy", rdp: "RDP server" };

function Row({ label, children, strong }: { label: ReactNode; children: ReactNode; strong?: boolean }) {
  return (
    <div className="flex items-start justify-between gap-3">
      <span className="text-muted">{label}</span>
      <span className={strong ? "text-right font-semibold tabular" : "text-right tabular"}>{children}</span>
    </div>
  );
}

function Checkout({ type, id }: { type: ServiceType; id: string }) {
  const router = useRouter();
  const src = SOURCES[type];
  const item = useApi<Item>(`${src.api}/${id}`);
  const quote = useApi<Quote>(`/api/orders/quote?service_type=${type}&item_id=${id}`);
  const wallet = useApi<Wallet>("/api/wallet");
  const payments = useApi<PaymentConfig>("/api/payments/config");
  const [busy, setBusy] = useState<"" | "wallet" | "paystack" | "reserve">("");
  const [error, setError] = useState("");

  if (item.loading || wallet.loading || quote.loading) return <Loading />;
  if (item.error || !item.data || !quote.data) {
    return (
      <Container className="py-8">
        <ErrorText>{item.error?.status === 404 ? `This ${src.noun} is no longer listed.` : (item.error ?? quote.error)?.message}</ErrorText>
        <ButtonLink href={src.back} variant="secondary" className="mt-4">Back to {src.backLabel}</ButtonLink>
      </Container>
    );
  }
  const it = item.data;
  const q = quote.data;
  const s = summarise(type, it);
  const w = wallet.data;
  const paystackOn = !!payments.data?.configured;
  const enough = !!w && w.balance >= q.total && w.currency === q.currency;
  const shortfall = w ? Math.max(0, q.total - w.balance) : q.total;

  async function placeOrder(mode: "wallet" | "paystack" | "reserve") {
    setError("");
    setBusy(mode);
    let order: Order | null = null;
    try {
      order = await api<Order>("/api/orders", { method: "POST", body: { service_type: type, item_id: it.id, pay_now: mode === "wallet" } });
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
      item.reload();
      quote.reload();
    }
  }

  const feeLabel = q.fee_amount === 0 ? "None" : kes(q.fee_amount);
  const feeHint = [q.fee_percent ? `${q.fee_percent}%` : "", q.fee_fixed ? `${kes(q.fee_fixed)} fixed` : ""].filter(Boolean).join(" + ");

  return (
    <Container className="max-w-4xl py-8">
      <Link href={type === "number" ? `/numbers/${it.id}` : src.back} className="text-[13px] text-muted hover:text-ink">
        ← Back to {type === "number" ? "number" : src.backLabel}
      </Link>
      <div className="mt-3">
        <PageHeader title="Checkout" description="Review your order. You are charged in Kenyan Shillings (KES); the USD price is shown for reference." />
      </div>
      <div className="grid gap-6 md:grid-cols-[1fr_320px]">
        <Panel>
          <div className="flex items-center justify-between">
            <p className="text-[13px] font-medium text-muted">Order summary</p>
            <ServiceTypeBadge type={type} />
          </div>
          <div className="mt-3 flex items-center gap-2">
            <IsoTag iso={it.country.iso_code} />
            {s.title}
          </div>
          <div className="mt-4">
            <Dl items={s.specs} />
          </div>
          <Notice tone="neutral" className="mt-4">{s.notice}</Notice>
        </Panel>

        <Panel className="h-fit">
          <p className="text-[13px] font-medium text-muted">Payment</p>
          <div className="mt-3 space-y-2.5 text-sm">
            <Row label="Product">{s.name}</Row>
            <Row label="Service">{SERVICE_LABEL[type]}</Row>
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
            {!enough && <div className="mt-1.5"><Row label={<span className="text-bad">Shortfall</span>}><span className="text-bad">{kes(shortfall)}</span></Row></div>}
          </div>

          <div className="mt-4 space-y-2">
            {!s.available ? (
              <Notice tone="warn">{s.unavailable}</Notice>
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
                      <ButtonLink href={`/wallet?amount=${Math.ceil(shortfall / 100)}&return=/checkout/${type}/${it.id}`} variant="secondary" className="w-full">
                        Add funds to wallet instead
                      </ButtonLink>
                    )}
                    <Button variant="secondary" className="w-full" loading={busy === "reserve"} disabled={!!busy} onClick={() => placeOrder("reserve")}>
                      {s.reserveLabel}
                    </Button>
                    <p className="text-xs text-muted">A reservation holds it for 30 minutes.</p>
                  </>
                )}
              </>
            )}
            <ErrorText>{error}</ErrorText>
          </div>
        </Panel>
      </div>
    </Container>
  );
}

export default function CheckoutPage({ params }: { params: Promise<{ type: string; id: string }> }) {
  const { type, id } = use(params);
  if (!(type in SOURCES) || !/^\d+$/.test(id)) {
    return (
      <Container className="py-8">
        <ErrorText>Unknown checkout item.</ErrorText>
      </Container>
    );
  }
  return (
    <RequireAuth>
      <Checkout type={type as ServiceType} id={id} />
    </RequireAuth>
  );
}
