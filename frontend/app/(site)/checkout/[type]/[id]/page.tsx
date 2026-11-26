"use client";

import Link from "next/link";
import { Suspense, use, type ReactNode } from "react";
import { NumberCheckout } from "@/components/checkout/number-checkout";
import { PaymentPanel } from "@/components/checkout/payment-panel";
import { RequireAuth } from "@/components/require-auth";
import { ServiceTypeBadge } from "@/components/status";
import { ButtonLink, Container, Dl, ErrorText, IsoTag, Loading, Notice, PageHeader, Panel } from "@/components/ui";
import { AUTH_LABEL, IP_TYPE_LABEL, IP_VERSION_LABEL, IPV6_NOTE, PROTOCOL_LABEL, ROTATION_LABEL, duration, gb } from "@/lib/format";
import { useApi } from "@/lib/use-api";
import type { ProxyProduct, Quote, RDPPlan } from "@/lib/types";

type ProductType = "proxy" | "rdp";
type Item = ProxyProduct | RDPPlan;

const SOURCES: Record<ProductType, { api: string; back: string; backLabel: string; noun: string }> = {
  proxy: { api: "/api/proxies", back: "/proxies", backLabel: "proxies", noun: "proxy" },
  rdp: { api: "/api/rdps", back: "/rdps", backLabel: "RDP plans", noun: "server" },
};

/** Normalises the three catalogue item shapes into one checkout summary. */
function summarise(type: ProductType, item: Item) {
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
        ["IP version", IP_VERSION_LABEL[p.ip_version]],
        ["Protocol", PROTOCOL_LABEL[p.protocol]],
        ["IP type", IP_TYPE_LABEL[p.ip_type]],
        ["Rotation", ROTATION_LABEL[p.rotation]],
        ["Authentication", AUTH_LABEL[p.auth_method]],
        ["Bandwidth", gb(p.bandwidth_gb)],
        ["Period", `${duration(p.duration_days)} from delivery`],
      ] as [string, ReactNode][],
      notice: "After payment our team prepares your proxy. Host, port and login appear in My Services once it is active; they are visible only to you.",
      warning: p.ip_version === "ipv6" ? IPV6_NOTE : undefined,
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
    warning: undefined as string | undefined,
    reserveLabel: "Reserve, pay later",
  };
}

const SERVICE_LABEL: Record<ProductType, string> = { proxy: "Proxy", rdp: "RDP server" };

function ProductCheckout({ type, id }: { type: ProductType; id: string }) {
  const src = SOURCES[type];
  const item = useApi<Item>(`${src.api}/${id}`);
  const quote = useApi<Quote>(`/api/orders/quote?service_type=${type}&item_id=${id}`);

  if (item.loading || quote.loading) return <Loading />;
  if (item.error || !item.data || !quote.data) {
    return (
      <Container className="py-8">
        <ErrorText>{item.error?.status === 404 ? `This ${src.noun} is no longer listed.` : (item.error ?? quote.error)?.message}</ErrorText>
        <ButtonLink href={src.back} variant="secondary" className="mt-4">Back to {src.backLabel}</ButtonLink>
      </Container>
    );
  }
  const it = item.data;
  const s = summarise(type, it);

  return (
    <Container className="max-w-4xl py-8">
      <Link href={src.back} className="text-[13px] text-muted hover:text-ink">
        ← Back to {src.backLabel}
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
          {s.warning && <Notice tone="warn" className="mt-4">{s.warning}</Notice>}
          <Notice tone="neutral" className="mt-4">{s.notice}</Notice>
        </Panel>
        <PaymentPanel
          quote={quote.data}
          name={s.name}
          serviceLabel={SERVICE_LABEL[type]}
          available={s.available}
          unavailable={s.unavailable}
          reserveLabel={s.reserveLabel}
          orderBody={{ service_type: type, item_id: it.id }}
          returnPath={`/checkout/${type}/${it.id}`}
          onFailed={() => {
            item.reload();
            quote.reload();
          }}
        />
      </div>
    </Container>
  );
}

export default function CheckoutPage({ params }: { params: Promise<{ type: string; id: string }> }) {
  const { type, id } = use(params);
  if (type === "number" && /^[a-z0-9-]{2,40}$/.test(id)) {
    // Numbers are bought by service: /checkout/number/<service-slug>?country=KE&mode=…
    return (
      <RequireAuth>
        <Suspense fallback={<Loading />}>
          <NumberCheckout slug={id} />
        </Suspense>
      </RequireAuth>
    );
  }
  if (!(type in SOURCES) || !/^\d+$/.test(id)) {
    return (
      <Container className="py-8">
        <ErrorText>Unknown checkout item.</ErrorText>
      </Container>
    );
  }
  return (
    <RequireAuth>
      <ProductCheckout type={type as ProductType} id={id} />
    </RequireAuth>
  );
}
