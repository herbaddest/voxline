"use client";

import Link from "next/link";
import { use, useMemo, useState } from "react";
import { Price } from "@/components/price";
import { ButtonLink, Container, EmptyState, ErrorText, Input, IsoTag, Loading, Notice, PageHeader, Panel, Table, Td, Th } from "@/components/ui";
import { useApi } from "@/lib/use-api";
import type { CountryOffer, Money, NumberServiceDetail } from "@/lib/types";

function Cell({ m }: { m: Money | null }) {
  return m ? <Price usd={m.price_usd} kes={m.price_kes} size="sm" /> : <span className="text-xs text-muted">—</span>;
}

function cheapest(o: CountryOffer): Money | null {
  return [o.activation, o.rental_7d, o.rental_30d].filter((m): m is Money => !!m).sort((a, b) => a.price_kes - b.price_kes)[0] ?? null;
}

function Stock({ o }: { o: CountryOffer }) {
  if (o.sms_stock === 0 && o.voice_stock === 0) return <span className="text-xs text-muted">None free</span>;
  return (
    <span className="text-[13px] tabular">
      {o.sms_stock} SMS
      <span className="text-muted"> · </span>
      {o.voice_stock > 0 ? `${o.voice_stock} voice` : <span className="text-muted">no voice</span>}
    </span>
  );
}

export default function ServiceCountriesPage({ params }: { params: Promise<{ service: string }> }) {
  const { service } = use(params);
  const { data: svc, error, loading } = useApi<NumberServiceDetail>(`/api/number-services/${service}`);
  const [term, setTerm] = useState("");

  const rows = useMemo(() => {
    const all = svc?.countries ?? [];
    const t = term.trim().toLowerCase();
    const list = t ? all.filter((o) => o.country.name.toLowerCase().includes(t) || o.country.iso_code.toLowerCase() === t || o.country.dial_code.includes(t)) : all;
    // countries with free numbers first
    return [...list].sort((a, b) => Number(b.sms_stock + b.voice_stock > 0) - Number(a.sms_stock + a.voice_stock > 0));
  }, [svc, term]);

  const href = (o: CountryOffer) => `/checkout/number/${service}?country=${o.country.iso_code}`;

  return (
    <Container className="py-8">
      <Link href="/numbers" className="text-[13px] text-muted hover:text-ink">← All services</Link>
      {loading && <Loading />}
      {error && (
        <div className="mt-4">
          <ErrorText>{error.status === 404 ? "This service is not offered." : error.message}</ErrorText>
        </div>
      )}
      {svc && (
        <div className="mt-3">
          <PageHeader
            title={`${svc.name} numbers`}
            description={
              svc.is_general
                ? "Receives codes and messages from any sender. Pick a country; a free number there is assigned when you order."
                : `Receives ${svc.name} codes. Pick a country; a free number there is assigned when you order.`
            }
          />
          {!svc.telecom_connected && (
            <Notice tone="warn" className="mb-4" title="Codes cannot be received yet">
              No telecom provider is connected to Voxline, so numbers do not receive SMS or calls at the moment. Orders are activated manually;
              an activation without a code is refunded automatically.
            </Notice>
          )}
          <Panel padded={false}>
            <div className="flex flex-col gap-2 border-b border-line px-5 py-3 sm:flex-row sm:items-center sm:justify-between">
              <span className="text-[13px] text-muted">
                Activation holds the number for {svc.activation_minutes} minutes. Rentals keep it for {svc.rental_terms.join(" or ")} days.
              </span>
              <Input className="sm:w-56" placeholder="Search countries" value={term} onChange={(e) => setTerm(e.target.value)} aria-label="Search countries" />
            </div>
            {rows.length === 0 ? (
              <EmptyState title={term ? "No matching country" : "Not offered in any country yet"} />
            ) : (
              <>
                <div className="hidden md:block">
                  <Table>
                    <thead>
                      <tr>
                        <Th>Country</Th>
                        <Th>Activation</Th>
                        <Th>7-day rental</Th>
                        <Th>30-day rental</Th>
                        <Th>Free numbers</Th>
                        <Th className="text-right"><span className="sr-only">Select</span></Th>
                      </tr>
                    </thead>
                    <tbody>
                      {rows.map((o) => {
                        const none = o.sms_stock + o.voice_stock === 0;
                        return (
                          <tr key={o.country.iso_code}>
                            <Td>
                              <span className="flex items-center gap-2">
                                <IsoTag iso={o.country.iso_code} />
                                {o.country.name}
                                <span className="text-xs text-muted">{o.country.dial_code}</span>
                              </span>
                            </Td>
                            <Td><Cell m={o.activation} /></Td>
                            <Td><Cell m={o.rental_7d} /></Td>
                            <Td><Cell m={o.rental_30d} /></Td>
                            <Td><Stock o={o} /></Td>
                            <Td className="text-right">
                              {none ? (
                                <span className="text-xs text-muted">Unavailable</span>
                              ) : (
                                <ButtonLink href={href(o)} size="sm" variant="secondary">Select</ButtonLink>
                              )}
                            </Td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </Table>
                </div>
                <ul className="divide-y divide-line md:hidden">
                  {rows.map((o) => {
                    const none = o.sms_stock + o.voice_stock === 0;
                    const from = cheapest(o);
                    return (
                      <li key={o.country.iso_code} className="flex items-center gap-3 px-4 py-3">
                        <IsoTag iso={o.country.iso_code} />
                        <span className="min-w-0 flex-1">
                          <span className="block truncate text-sm">{o.country.name}</span>
                          <Stock o={o} />
                        </span>
                        {from && <Price usd={from.price_usd} kes={from.price_kes} size="sm" align="right" />}
                        {none ? (
                          <span className="text-xs text-muted">Unavailable</span>
                        ) : (
                          <ButtonLink href={href(o)} size="sm" variant="secondary">Select</ButtonLink>
                        )}
                      </li>
                    );
                  })}
                </ul>
              </>
            )}
          </Panel>
          <p className="mt-3 text-xs text-muted">Prices are per number. Voice-call delivery costs the same as SMS and needs a number that supports calls.</p>
        </div>
      )}
    </Container>
  );
}
