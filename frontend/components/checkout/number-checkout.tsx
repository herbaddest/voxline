"use client";

import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import type { ReactNode } from "react";
import { PaymentPanel } from "@/components/checkout/payment-panel";
import { ServiceTypeBadge } from "@/components/status";
import { ButtonLink, Container, Dl, ErrorText, IsoTag, Loading, Notice, PageHeader, Panel, cx } from "@/components/ui";
import { qs } from "@/lib/api";
import { DELIVERY_LABEL, kes, usd } from "@/lib/format";
import { useApi } from "@/lib/use-api";
import type { CountryOffer, DeliveryMethod, Money, NumberMode, NumberServiceDetail, Quote } from "@/lib/types";

type Choice = { key: string; mode: NumberMode; days: number | null; title: string; body: string; price: Money | null };

function choices(offer: CountryOffer, minutes: number): Choice[] {
  return [
    { key: "activation", mode: "activation", days: null, title: "Activation", price: offer.activation,
      body: `One code. The number is held for ${minutes} minutes; if no code arrives, you are refunded automatically.` },
    { key: "rental-7", mode: "rental", days: 7, title: "Rental · 7 days", price: offer.rental_7d,
      body: "The same number for 7 days. Receive codes as often as you need." },
    { key: "rental-30", mode: "rental", days: 30, title: "Rental · 30 days", price: offer.rental_30d,
      body: "The same number for 30 days. Receive codes as often as you need." },
  ];
}

function Option({ selected, disabled, onClick, children }: { selected: boolean; disabled?: boolean; onClick: () => void; children: ReactNode }) {
  return (
    <button
      type="button"
      role="radio"
      aria-checked={selected}
      disabled={disabled}
      onClick={onClick}
      className={cx(
        "flex w-full items-start gap-3 rounded border px-3.5 py-3 text-left text-sm transition-colors",
        selected ? "border-accent bg-accent-soft" : "border-line-strong bg-panel hover:bg-subtle",
        disabled && "cursor-not-allowed opacity-50 hover:bg-panel",
      )}
    >
      <span className={cx("mt-0.5 flex h-4 w-4 shrink-0 items-center justify-center rounded-full border", selected ? "border-accent" : "border-line-strong")}>
        {selected && <span className="h-2 w-2 rounded-full bg-accent" />}
      </span>
      <span className="min-w-0 flex-1">{children}</span>
    </button>
  );
}

export function NumberCheckout({ slug }: { slug: string }) {
  const router = useRouter();
  const pathname = usePathname();
  const params = useSearchParams();
  const iso = (params.get("country") || "").toUpperCase();
  const detail = useApi<NumberServiceDetail>(`/api/number-services/${slug}`);

  const svc = detail.data;
  const offer = svc?.countries.find((c) => c.country.iso_code === iso) ?? null;
  const opts = offer && svc ? choices(offer, svc.activation_minutes) : [];
  const wanted = params.get("mode") === "rental" ? `rental-${params.get("days") || "30"}` : params.get("mode") === "activation" ? "activation" : "";
  const choice = opts.find((o) => o.key === wanted && o.price) ?? opts.find((o) => o.price) ?? null;
  const defaultDelivery: DeliveryMethod = offer && offer.sms_stock === 0 && offer.voice_stock > 0 ? "voice" : "sms";
  const delivery: DeliveryMethod = params.get("delivery") === "voice" || params.get("delivery") === "sms" ? (params.get("delivery") as DeliveryMethod) : defaultDelivery;

  const quoteParams = choice
    ? qs({ service_type: "number", number_service: slug, country: iso, mode: choice.mode, rental_days: choice.days ?? undefined, delivery })
    : null;
  const quote = useApi<Quote>(quoteParams ? `/api/orders/quote${quoteParams}` : null);

  function update(next: Record<string, string | undefined>) {
    const s = new URLSearchParams(params.toString());
    for (const [k, v] of Object.entries(next)) {
      if (v) s.set(k, v);
      else s.delete(k);
    }
    router.replace(`${pathname}?${s}`, { scroll: false });
  }

  if (detail.loading) return <Loading />;
  if (detail.error || !svc) {
    return (
      <Container className="py-8">
        <ErrorText>{detail.error?.status === 404 ? "This service is not offered." : detail.error?.message}</ErrorText>
        <ButtonLink href="/numbers" variant="secondary" className="mt-4">Back to numbers</ButtonLink>
      </Container>
    );
  }
  if (!offer || !choice) {
    return (
      <Container className="py-8">
        <ErrorText>{svc.name} numbers are not offered in this country.</ErrorText>
        <ButtonLink href={`/numbers/${slug}`} variant="secondary" className="mt-4">Choose a country</ButtonLink>
      </Container>
    );
  }

  const stock = delivery === "voice" ? offer.voice_stock : offer.sms_stock;
  const howTo = delivery === "voice" ? "voice-call" : "SMS";
  const returnPath = `${pathname}?${params.toString()}`;
  const senders = svc.is_general ? "from any sender" : `from ${svc.name}`;

  return (
    <Container className="max-w-4xl py-8">
      <Link href={`/numbers/${slug}`} className="text-[13px] text-muted hover:text-ink">
        ← Back to {svc.name} countries
      </Link>
      <div className="mt-3">
        <PageHeader title="Checkout" description="Choose how you want to use the number. You pay with credits and get the number straight away." />
      </div>
      <div className="grid gap-6 md:grid-cols-[1fr_320px]">
        <div className="space-y-4">
          <Panel>
            <div className="flex items-center justify-between">
              <p className="text-[13px] font-medium text-muted">Order summary</p>
              <ServiceTypeBadge type="number" />
            </div>
            <div className="mt-3 flex items-center gap-2">
              <IsoTag iso={offer.country.iso_code} />
              <span className="text-lg font-medium">{svc.name} number</span>
            </div>
            <div className="mt-3">
              <Dl
                items={[
                  ["Country", <span key="c">{offer.country.name} <Link href={`/numbers/${slug}`} className="ml-1 text-[13px] text-accent-dark underline-offset-2 hover:underline">Change</Link></span>],
                  ["Receives", svc.is_general ? "Codes and messages from any sender" : `${svc.name} codes`],
                  ["Number", "Assigned from free numbers in this country, shown after payment"],
                ]}
              />
            </div>
          </Panel>

          <Panel>
            <p className="text-sm font-medium">How long you need it</p>
            <div role="radiogroup" aria-label="Mode" className="mt-3 space-y-2">
              {opts.map((o) => (
                <Option key={o.key} selected={o.key === choice.key} disabled={!o.price} onClick={() => update({ mode: o.mode, days: o.days ? String(o.days) : undefined })}>
                  <span className="flex items-start justify-between gap-3">
                    <span className="font-medium">{o.title}</span>
                    {o.price ? (
                      <span className="text-right tabular leading-tight">
                        <span className="block font-medium">{usd(o.price.price_usd)}</span>
                        <span className="block text-xs text-muted">{kes(o.price.price_kes)}</span>
                      </span>
                    ) : (
                      <span className="text-xs text-muted">Not offered here</span>
                    )}
                  </span>
                  <span className="mt-1 block text-[13px] text-muted">{o.body}</span>
                </Option>
              ))}
            </div>
          </Panel>

          <Panel>
            <p className="text-sm font-medium">How the code reaches you</p>
            <div role="radiogroup" aria-label="Delivery" className="mt-3 grid gap-2 sm:grid-cols-2">
              {(["sms", "voice"] as DeliveryMethod[]).map((d) => {
                const n = d === "voice" ? offer.voice_stock : offer.sms_stock;
                return (
                  <Option key={d} selected={d === delivery} disabled={n === 0} onClick={() => update({ delivery: d })}>
                    <span className="font-medium">{DELIVERY_LABEL[d]}</span>
                    <span className="mt-0.5 block text-[13px] text-muted">
                      {n === 0 ? `No ${d === "voice" ? "voice-capable" : "SMS"} numbers free in ${offer.country.name}` : d === "voice" ? "The code is read out in a call. Same price." : "The code arrives as a text message."}
                    </span>
                  </Option>
                );
              })}
            </div>
          </Panel>

          {!svc.telecom_connected && (
            <Notice tone="warn" title="Codes cannot be received yet">
              No telecom provider is connected to Voxline, so numbers do not receive SMS or calls at the moment. You can still place the
              order and you get the number straight away, but no code can arrive; an activation that gets no code within{" "}
              {svc.activation_minutes} minutes is refunded to your credits automatically.
            </Notice>
          )}
        </div>

        {quote.data ? (
          <PaymentPanel
            quote={quote.data}
            name={`${svc.name} · ${offer.country.name}`}
            serviceLabel={`${choice.title} · ${DELIVERY_LABEL[delivery]}`}
            available={stock > 0}
            unavailable={`No ${offer.country.name} numbers that receive ${howTo} codes ${senders} are free right now. Try another country or delivery method.`}
            reserveLabel="Reserve number, pay later"
            orderBody={{ service_type: "number", number_service: slug, country: iso, mode: choice.mode, rental_days: choice.days, delivery }}
            returnPath={returnPath}
            onFailed={() => {
              detail.reload();
              quote.reload();
            }}
          />
        ) : quote.error ? (
          <ErrorText>{quote.error.message}</ErrorText>
        ) : (
          <Loading />
        )}
      </div>
    </Container>
  );
}
