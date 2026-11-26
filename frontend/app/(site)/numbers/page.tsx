"use client";

import Link from "next/link";
import { Price } from "@/components/price";
import { Badge, Container, EmptyState, ErrorText, Loading, PageHeader, Panel } from "@/components/ui";
import { useApi } from "@/lib/use-api";
import type { NumberServiceSummary } from "@/lib/types";

const MODES: [string, string][] = [
  ["Activation", "One code. The number is held for a short window and the payment is refunded automatically if no code arrives."],
  ["Rental", "The same number for 7 or 30 days, receiving codes as often as you need."],
  ["SMS or voice call", "Choose how the code reaches you. Voice costs the same, on numbers that support calls."],
];

function ServiceRow({ s }: { s: NumberServiceSummary }) {
  const soldOut = s.countries_in_stock === 0;
  return (
    <li>
      <Link href={`/numbers/${s.slug}`} className="flex items-center gap-4 px-5 py-3.5 hover:bg-subtle">
        <span className="min-w-0 flex-1">
          <span className="flex flex-wrap items-center gap-2">
            <span className="font-medium">{s.name}</span>
            {s.is_general && <Badge tone="accent">Any sender</Badge>}
          </span>
          <span className="mt-0.5 block text-[13px] text-muted">
            {s.description || (s.is_general ? "Receives codes and messages from any sender." : `Receives ${s.name} codes.`)}
            {" · "}
            {soldOut ? "No numbers free right now" : `${s.countries_in_stock} ${s.countries_in_stock === 1 ? "country" : "countries"}`}
          </span>
        </span>
        {s.from_price && (
          <span className="flex items-center gap-2">
            <span className="hidden text-xs text-muted sm:inline">from</span>
            <Price usd={s.from_price.price_usd} kes={s.from_price.price_kes} size="sm" align="right" />
          </span>
        )}
        <span aria-hidden className="text-muted">›</span>
      </Link>
    </li>
  );
}

export default function NumbersPage() {
  const { data, error, loading } = useApi<NumberServiceSummary[]>("/api/number-services");
  const general = data?.filter((s) => s.is_general) ?? [];
  const specific = data?.filter((s) => !s.is_general) ?? [];

  return (
    <Container className="py-8">
      <PageHeader
        title="Numbers"
        description="Choose what the number is for, then a country. A free number in that country is assigned when you order."
      />
      <div className="grid gap-6 lg:grid-cols-[1fr_280px]">
        <div className="space-y-4">
          {error && <ErrorText>{error.message}</ErrorText>}
          {loading && !data && <Loading />}
          {data && data.length === 0 && (
            <Panel padded={false}>
              <EmptyState title="No number services yet">Services appear here once an administrator adds them.</EmptyState>
            </Panel>
          )}
          {general.length > 0 && (
            <Panel padded={false}>
              <p className="border-b border-line px-5 py-2.5 text-xs font-medium text-muted">General use</p>
              <ul className="divide-y divide-line">{general.map((s) => <ServiceRow key={s.slug} s={s} />)}</ul>
            </Panel>
          )}
          {specific.length > 0 && (
            <Panel padded={false}>
              <p className="border-b border-line px-5 py-2.5 text-xs font-medium text-muted">For one service</p>
              <ul className="divide-y divide-line">{specific.map((s) => <ServiceRow key={s.slug} s={s} />)}</ul>
            </Panel>
          )}
        </div>
        <aside>
          <Panel>
            <p className="text-sm font-medium">How numbers work</p>
            <dl className="mt-3 space-y-3 text-[13px]">
              {MODES.map(([k, v]) => (
                <div key={k}>
                  <dt className="font-medium text-ink">{k}</dt>
                  <dd className="mt-0.5 leading-relaxed text-muted">{v}</dd>
                </div>
              ))}
            </dl>
          </Panel>
        </aside>
      </div>
    </Container>
  );
}
