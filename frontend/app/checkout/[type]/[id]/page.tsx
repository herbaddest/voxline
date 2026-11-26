"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { use, useState, type ReactNode } from "react";
import { RequireAuth } from "@/components/require-auth";
import { ServiceTypeBadge } from "@/components/status";
import { Button, ButtonLink, Container, Dl, ErrorText, IsoTag, Loading, Notice, PageHeader, Panel } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import {
  AUTH_LABEL, IP_TYPE_LABEL, NUMBER_TYPE_LABEL, PROTOCOL_LABEL, ROTATION_LABEL, duration, gb, money, period, prettyNumber,
} from "@/lib/format";
import { useApi } from "@/lib/use-api";
import type { Order, PhoneNumber, ProxyProduct, RDPPlan, ServiceType, Wallet } from "@/lib/types";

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

function Checkout({ type, id }: { type: ServiceType; id: string }) {
  const router = useRouter();
  const src = SOURCES[type];
  const item = useApi<Item>(`${src.api}/${id}`);
  const wallet = useApi<Wallet>("/api/wallet");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  if (item.loading || wallet.loading) return <Loading />;
  if (item.error || !item.data) {
    return (
      <Container className="py-8">
        <ErrorText>{item.error?.status === 404 ? `This ${src.noun} is no longer listed.` : item.error?.message}</ErrorText>
        <ButtonLink href={src.back} variant="secondary" className="mt-4">Back to {src.backLabel}</ButtonLink>
      </Container>
    );
  }
  const it = item.data;
  const s = summarise(type, it);
  const w = wallet.data;
  const enough = !!w && w.balance >= it.price && w.currency === it.currency;
  const shortfall = w ? Math.max(0, it.price - w.balance) : it.price;

  async function placeOrder(payNow: boolean) {
    setError("");
    setBusy(true);
    try {
      const order = await api<Order>("/api/orders", { method: "POST", body: { service_type: type, item_id: it.id, pay_now: payNow } });
      router.push(`/progress/${order.reference}`);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Could not place the order.");
      setBusy(false);
      item.reload();
    }
  }

  return (
    <Container className="max-w-3xl py-8">
      <Link href={type === "number" ? `/numbers/${it.id}` : src.back} className="text-[13px] text-muted hover:text-ink">
        ← Back to {type === "number" ? "number" : src.backLabel}
      </Link>
      <div className="mt-3">
        <PageHeader title="Checkout" description="Review your order. Payment is taken from your Voxline wallet." />
      </div>
      <div className="grid gap-6 md:grid-cols-[1fr_280px]">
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
            <Dl
              items={[
                ...s.specs,
                ["Price", <span key="p" className="font-medium tabular">{money(it.price, it.currency)} <span className="font-normal text-muted">{s.priceSuffix}</span></span>],
              ]}
            />
          </div>
          <Notice tone="neutral" className="mt-4">{s.notice}</Notice>
        </Panel>

        <Panel className="h-fit">
          <p className="text-[13px] text-muted">Wallet balance</p>
          <p className="mt-1 text-lg font-semibold tabular">{w ? money(w.balance, w.currency) : "—"}</p>
          <div className="mt-4 space-y-2 border-t border-line pt-4 text-sm">
            <div className="flex justify-between"><span className="text-muted">Total</span><span className="font-medium tabular">{money(it.price, it.currency)}</span></div>
            {!enough && <div className="flex justify-between text-bad"><span>Shortfall</span><span className="tabular">{money(shortfall, it.currency)}</span></div>}
          </div>
          <div className="mt-5 space-y-2">
            {!s.available ? (
              <Notice tone="warn">{s.unavailable}</Notice>
            ) : enough ? (
              <Button className="w-full" loading={busy} onClick={() => placeOrder(true)}>
                Pay {money(it.price, it.currency)} from wallet
              </Button>
            ) : (
              <>
                <ButtonLink href={`/wallet?amount=${Math.ceil(shortfall / 100)}&return=/checkout/${type}/${it.id}`} className="w-full">
                  Add funds to wallet
                </ButtonLink>
                <Button variant="secondary" className="w-full" loading={busy} onClick={() => placeOrder(false)}>
                  {s.reserveLabel}
                </Button>
                <p className="text-xs text-muted">A reservation holds it for 30 minutes while you add funds.</p>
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
