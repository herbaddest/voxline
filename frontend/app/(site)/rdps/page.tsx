"use client";

import Link from "next/link";
import { Suspense } from "react";
import { Availability, CountryFilter, ResultsPanel, useFilters } from "@/components/catalog/browser";
import { Badge, Container, IsoTag, Loading, PageHeader, Select, cx } from "@/components/ui";
import { qs } from "@/lib/api";
import { OS_FAMILY_LABEL, duration, gb } from "@/lib/format";
import { useApi } from "@/lib/use-api";
import type { Country, Page, RDPPlan } from "@/lib/types";
import { Price } from "@/components/price";

const PAGE_SIZE = 18;

function PlanCard({ p }: { p: RDPPlan }) {
  const specs: [string, string][] = [
    ["CPU", `${p.cpu_cores} vCPU`],
    ["RAM", `${p.ram_gb} GB`],
    ["Storage", `${p.storage_gb} GB ${p.storage_type}`],
    ["Bandwidth", gb(p.bandwidth_gb)],
  ];
  return (
    <li className={cx("flex flex-col rounded-md border border-line bg-panel", !p.in_stock && "opacity-70")}>
      <div className="border-b border-line px-4 py-3">
        <div className="flex items-center justify-between gap-2">
          <span className="truncate font-medium">{p.name}</span>
          <Badge tone="accent">{OS_FAMILY_LABEL[p.os_family]}</Badge>
        </div>
        <p className="mt-0.5 flex items-center gap-1.5 text-[13px] text-muted">
          <IsoTag iso={p.country.iso_code} />
          <span className="truncate">{[p.location, p.country.name].filter(Boolean).join(", ")}</span>
        </p>
      </div>
      <dl className="grid grid-cols-2 gap-px bg-line">
        {specs.map(([k, v]) => (
          <div key={k} className="bg-panel px-4 py-2.5">
            <dt className="text-[11px] text-muted">{k}</dt>
            <dd className="text-[13px] font-medium tabular">{v}</dd>
          </div>
        ))}
      </dl>
      <div className="border-t border-line px-4 py-2.5 text-[13px] text-muted">
        {p.os_name}{p.admin_access && " · Full admin access"}
      </div>
      <div className="mt-auto flex items-end justify-between gap-3 border-t border-line px-4 py-3">
        <div>
          <Price usd={p.price_usd} kes={p.price_kes} />
          <p className="mt-0.5 text-[11px] text-muted">for {duration(p.duration_days)}</p>
          <div className="mt-1"><Availability inStock={p.in_stock} label={p.stock_label} /></div>
        </div>
        {p.in_stock ? (
          <Link href={`/checkout/rdp/${p.id}`} className="inline-flex h-8 items-center rounded border border-accent bg-accent px-3 text-[13px] font-medium text-white hover:bg-accent-dark">
            Select
          </Link>
        ) : (
          <span className="text-[13px] text-muted">Unavailable</span>
        )}
      </div>
    </li>
  );
}

function RDPBrowser() {
  const f = useFilters("/rdps");
  const country = f.get("country");
  const countries = useApi<Country[]>("/api/rdps/countries");
  const list = useApi<Page<RDPPlan>>(
    `/api/rdps${qs({ country, os_family: f.get("os"), min_ram: f.get("ram"), in_stock: f.get("in_stock") === "1" || undefined, sort: f.get("sort") || "price_asc", page: f.page, page_size: PAGE_SIZE })}`,
  );
  const selected = countries.data?.find((c) => c.iso_code === country);

  return (
    <Container className="py-8">
      <PageHeader title="RDPs" description="Remote desktop servers with dedicated resources. Login details are shown only to you, in My Services." />
      <div className="grid gap-6 lg:grid-cols-[240px_1fr]">
        <CountryFilter countries={countries.data} value={country} onChange={(iso) => f.update({ country: iso })} unit="plans" />
        <section className="min-w-0">
          <div className="mb-3 grid gap-2 sm:grid-cols-[1fr_1fr_1fr_auto]">
            <Select value={f.get("os")} onChange={(e) => f.update({ os: e.target.value || undefined })} aria-label="Operating system">
              <option value="">All operating systems</option>
              {Object.entries(OS_FAMILY_LABEL).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
            </Select>
            <Select value={f.get("ram")} onChange={(e) => f.update({ ram: e.target.value || undefined })} aria-label="Minimum RAM">
              <option value="">Any RAM</option>
              {[4, 8, 16, 32].map((r) => <option key={r} value={r}>{r} GB or more</option>)}
            </Select>
            <Select value={f.get("sort") || "price_asc"} onChange={(e) => f.update({ sort: e.target.value })} aria-label="Sort">
              <option value="price_asc">Price: low to high</option>
              <option value="price_desc">Price: high to low</option>
              <option value="ram">Most RAM</option>
              <option value="newest">Newest first</option>
            </Select>
            <label className="flex h-9 items-center gap-2 rounded border border-line-strong bg-panel px-3 text-[13px]">
              <input type="checkbox" checked={f.get("in_stock") === "1"} onChange={(e) => f.update({ in_stock: e.target.checked ? "1" : undefined })} className="accent-[#777b63]" />
              In stock only
            </label>
          </div>
          <ResultsPanel
            data={list.data} error={list.error} loading={list.loading} noun={["plan", "plans"]} countryName={selected?.name}
            filtered={f.active} onClear={f.clear} page={f.page} pageSize={PAGE_SIZE} onPage={(p) => f.update({ page: String(p) })}
            emptyHint="Try another country, operating system or RAM size."
          >
            {(items) => <ul className="grid gap-3 p-4 sm:grid-cols-2 xl:grid-cols-3">{items.map((p) => <PlanCard key={p.id} p={p} />)}</ul>}
          </ResultsPanel>
          <p className="mt-3 text-xs text-muted">Servers are set up by our team after payment. The billing period starts when the server is delivered.</p>
        </section>
      </div>
    </Container>
  );
}

export default function RDPsPage() {
  return <Suspense fallback={<Loading />}><RDPBrowser /></Suspense>;
}
