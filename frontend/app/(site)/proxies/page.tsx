"use client";

import Link from "next/link";
import { Suspense } from "react";
import { Availability, CountryFilter, ResultsPanel, Spec, useFilters } from "@/components/catalog/browser";
import { Badge, Container, IsoTag, Loading, Notice, PageHeader, Select, cx } from "@/components/ui";
import { qs } from "@/lib/api";
import { AUTH_LABEL, IP_TYPE_LABEL, IP_VERSION_LABEL, IPV6_NOTE, PROTOCOL_LABEL, ROTATION_LABEL, duration, gb } from "@/lib/format";
import { useApi } from "@/lib/use-api";
import type { Country, Page, ProxyProduct } from "@/lib/types";
import { Price } from "@/components/price";

const PAGE_SIZE = 20;

function ProxyRow({ p }: { p: ProxyProduct }) {
  return (
    <li>
      <Link
        href={p.in_stock ? `/checkout/proxy/${p.id}` : "#"}
        aria-disabled={!p.in_stock}
        onClick={(e) => !p.in_stock && e.preventDefault()}
        className={cx("block px-5 py-4 transition-colors", p.in_stock ? "hover:bg-[#fbfaf8]" : "cursor-default opacity-70")}
      >
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2">
              <IsoTag iso={p.country.iso_code} />
              <span className="font-medium">{p.name}</span>
              <Badge tone="accent">{PROTOCOL_LABEL[p.protocol]}</Badge>
              <Badge tone={p.ip_version === "ipv6" ? "warn" : "neutral"}>{IP_VERSION_LABEL[p.ip_version]}</Badge>
            </div>
            <p className="mt-0.5 text-[13px] text-muted">{[p.city, p.country.name].filter(Boolean).join(", ")}{p.description && ` · ${p.description}`}</p>
            {p.ip_version === "ipv6" && <p className="mt-0.5 text-xs text-warn">Only for sites that support IPv6. Not Google search or YouTube.</p>}
          </div>
          <div className="text-right">
            <Price usd={p.price_usd} kes={p.price_kes} align="right" />
            <p className="mt-0.5 text-[11px] text-muted">for {duration(p.duration_days)}</p>
          </div>
        </div>
        <dl className="mt-3 grid grid-cols-2 gap-x-4 gap-y-2 sm:grid-cols-5">
          <Spec label="IP type">{IP_TYPE_LABEL[p.ip_type]}</Spec>
          <Spec label="Rotation">{ROTATION_LABEL[p.rotation]}</Spec>
          <Spec label="Authentication">{AUTH_LABEL[p.auth_method]}</Spec>
          <Spec label="Bandwidth">{gb(p.bandwidth_gb)}</Spec>
          <div className="col-span-2 flex items-end justify-between gap-2 sm:col-span-1 sm:flex-col sm:items-end sm:justify-end">
            <Availability inStock={p.in_stock} label={p.stock_label} />
            {p.in_stock && <span className="text-[13px] font-medium text-accent">Select →</span>}
          </div>
        </dl>
      </Link>
    </li>
  );
}

function ProxiesBrowser() {
  const f = useFilters("/proxies");
  const country = f.get("country");
  const countries = useApi<Country[]>("/api/proxies/countries");
  const list = useApi<Page<ProxyProduct>>(
    `/api/proxies${qs({ country, protocol: f.get("protocol"), ip_type: f.get("ip_type"), ip_version: f.get("ip_version"), in_stock: f.get("in_stock") === "1" || undefined, sort: f.get("sort") || "price_asc", page: f.page, page_size: PAGE_SIZE })}`,
  );
  const selected = countries.data?.find((c) => c.iso_code === country);

  return (
    <Container className="py-8">
      <PageHeader title="Proxies" description="Dedicated and rotating proxies by country. Connection details are delivered privately to your account." />
      <div className="grid gap-6 lg:grid-cols-[240px_1fr]">
        <CountryFilter countries={countries.data} value={country} onChange={(iso) => f.update({ country: iso })} unit="products" />
        <section className="min-w-0">
          <div className="mb-3 grid gap-2 sm:grid-cols-2 xl:grid-cols-[1fr_1fr_1fr_1fr_auto]">
            <Select value={f.get("ip_version")} onChange={(e) => f.update({ ip_version: e.target.value || undefined })} aria-label="IP version">
              <option value="">IPv4 and IPv6</option>
              <option value="ipv4">IPv4 only</option>
              <option value="ipv6">IPv6 only</option>
            </Select>
            <Select value={f.get("protocol")} onChange={(e) => f.update({ protocol: e.target.value || undefined })} aria-label="Protocol">
              <option value="">All protocols</option>
              {Object.entries(PROTOCOL_LABEL).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
            </Select>
            <Select value={f.get("ip_type")} onChange={(e) => f.update({ ip_type: e.target.value || undefined })} aria-label="IP type">
              <option value="">All IP types</option>
              {Object.entries(IP_TYPE_LABEL).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
            </Select>
            <Select value={f.get("sort") || "price_asc"} onChange={(e) => f.update({ sort: e.target.value })} aria-label="Sort">
              <option value="price_asc">Price: low to high</option>
              <option value="price_desc">Price: high to low</option>
              <option value="duration">Shortest period</option>
              <option value="newest">Newest first</option>
            </Select>
            <label className="flex h-9 items-center gap-2 rounded border border-line-strong bg-panel px-3 text-[13px]">
              <input type="checkbox" checked={f.get("in_stock") === "1"} onChange={(e) => f.update({ in_stock: e.target.checked ? "1" : undefined })} className="accent-[#777b63]" />
              In stock only
            </label>
          </div>
          {f.get("ip_version") === "ipv6" && <Notice tone="warn" className="mb-3">{IPV6_NOTE}</Notice>}
          <ResultsPanel
            data={list.data} error={list.error} loading={list.loading} noun={["product", "products"]} countryName={selected?.name}
            filtered={f.active} onClear={f.clear} page={f.page} pageSize={PAGE_SIZE} onPage={(p) => f.update({ page: String(p) })}
            emptyHint="Try another country or protocol."
          >
            {(items) => <ul className="divide-y divide-line">{items.map((p) => <ProxyRow key={p.id} p={p} />)}</ul>}
          </ResultsPanel>
          <p className="mt-3 text-xs text-muted">
            Prices cover the full period shown. Every proxy starts at $8. IPv4 works on every site; IPv6 works only where sites support it.
            Proxies are delivered by our team after payment; your order’s Progress page shows each step.
          </p>
        </section>
      </div>
    </Container>
  );
}

export default function ProxiesPage() {
  return <Suspense fallback={<Loading />}><ProxiesBrowser /></Suspense>;
}
