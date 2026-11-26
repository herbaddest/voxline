"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense } from "react";
import { RequireAuth } from "@/components/require-auth";
import { ConnectionBadge, NumberStatusBadge, ServiceStatusBadge } from "@/components/status";
import { ButtonLink, Container, EmptyState, ErrorText, IsoTag, Loading, PageHeader, Panel, Table, Td, Th, cx } from "@/components/ui";
import { OS_FAMILY_LABEL, PROTOCOL_LABEL, IP_TYPE_LABEL, IP_VERSION_LABEL, date, prettyNumber, MODE_LABEL, DELIVERY_LABEL, dateTime } from "@/lib/format";
import { useApi } from "@/lib/use-api";
import type { MyNumber, MyProxy, MyRDP } from "@/lib/types";
import { Price } from "@/components/price";

const TABS = [
  ["numbers", "My Numbers"],
  ["proxies", "My Proxies"],
  ["rdps", "My RDPs"],
] as const;
type Tab = (typeof TABS)[number][0];

function Empty({ what, browse, href }: { what: string; browse: string; href: string }) {
  return (
    <EmptyState title={`You don’t have any ${what} yet`} action={<ButtonLink href={href}>{browse}</ButtonLink>}>
      Purchased {what} appear here after payment. Each order’s step-by-step status is on the{" "}
      <Link href="/progress" className="underline">Progress</Link> page.
    </EmptyState>
  );
}

function Expires({ at }: { at: string | null }) {
  return <>{at ? date(at) : "—"}</>;
}

function Paid({ usd, kes }: { usd: number | null; kes: number | null }) {
  return usd === null || kes === null ? <span className="text-muted">—</span> : <Price usd={usd} kes={kes} size="sm" />;
}

function NumbersTab() {
  const { data, error, loading } = useApi<MyNumber[]>("/api/my-services/numbers");
  if (error) return <div className="p-5"><ErrorText>{error.message}</ErrorText></div>;
  if (loading || !data) return <Loading />;
  if (!data.length) return <Empty what="numbers" browse="Browse numbers" href="/numbers" />;
  return (
    <Table>
      <thead><tr><Th>Number</Th><Th>Service</Th><Th>Country</Th><Th>Paid</Th><Th>Expires</Th><Th>Status</Th><Th /></tr></thead>
      <tbody>
        {data.map((n) => (
          <tr key={n.id}>
            <Td className="font-mono font-medium tabular whitespace-nowrap">{prettyNumber(n.number, n.country.dial_code)}</Td>
            <Td className="whitespace-nowrap">
              {n.number_service ?? "—"}
              <span className="block text-xs text-muted">{n.number_mode ? MODE_LABEL[n.number_mode] : "Rental"}{n.delivery_method ? ` · ${DELIVERY_LABEL[n.delivery_method]}` : ""}</span>
            </Td>
            <Td><span className="flex items-center gap-2 whitespace-nowrap"><IsoTag iso={n.country.iso_code} />{n.country.name}</span></Td>
            <Td><Paid usd={n.paid_usd} kes={n.paid_amount} /></Td>
            <Td className="whitespace-nowrap">{n.number_mode === "activation" ? dateTime(n.expires_at) : n.expires_at ? date(n.expires_at) : "No expiry"}</Td>
            <Td><div className="flex flex-wrap gap-1.5"><NumberStatusBadge status={n.status} /><ConnectionBadge status={n.connection_status} /></div></Td>
            <Td className="text-right"><ButtonLink href={`/my-services/numbers/${n.id}`} variant="secondary" size="sm">Manage</ButtonLink></Td>
          </tr>
        ))}
      </tbody>
    </Table>
  );
}

function ProxiesTab() {
  const { data, error, loading } = useApi<MyProxy[]>("/api/my-services/proxies");
  if (error) return <div className="p-5"><ErrorText>{error.message}</ErrorText></div>;
  if (loading || !data) return <Loading />;
  if (!data.length) return <Empty what="proxies" browse="Browse proxies" href="/proxies" />;
  return (
    <Table>
      <thead><tr><Th>Proxy</Th><Th>Location</Th><Th>Type</Th><Th>Paid</Th><Th>Expires</Th><Th>Status</Th><Th /></tr></thead>
      <tbody>
        {data.map((p) => (
          <tr key={p.id}>
            <Td><span className="font-medium">{p.product_name}</span><span className="block font-mono text-xs text-muted">{p.order_reference}</span></Td>
            <Td><span className="flex items-center gap-2 whitespace-nowrap"><IsoTag iso={p.country_iso} />{p.city || p.country_name}</span></Td>
            <Td className="text-[13px] whitespace-nowrap">{PROTOCOL_LABEL[p.protocol]}<span className="block text-xs text-muted">{IP_TYPE_LABEL[p.ip_type]} · {IP_VERSION_LABEL[p.ip_version]}</span></Td>
            <Td><Paid usd={p.paid_usd} kes={p.paid_amount} /></Td>
            <Td className="whitespace-nowrap"><Expires at={p.expires_at} /></Td>
            <Td><ServiceStatusBadge status={p.service_status} /></Td>
            <Td className="text-right"><ButtonLink href={`/my-services/proxies/${p.id}`} variant="secondary" size="sm">{p.service_status === "active" ? "Connect" : "Details"}</ButtonLink></Td>
          </tr>
        ))}
      </tbody>
    </Table>
  );
}

function RDPsTab() {
  const { data, error, loading } = useApi<MyRDP[]>("/api/my-services/rdps");
  if (error) return <div className="p-5"><ErrorText>{error.message}</ErrorText></div>;
  if (loading || !data) return <Loading />;
  if (!data.length) return <Empty what="RDP servers" browse="Browse RDP plans" href="/rdps" />;
  return (
    <Table>
      <thead><tr><Th>Server</Th><Th>Location</Th><Th>Specs</Th><Th>Paid</Th><Th>Expires</Th><Th>Status</Th><Th /></tr></thead>
      <tbody>
        {data.map((r) => (
          <tr key={r.id}>
            <Td><span className="font-medium">{r.plan_name}</span><span className="block font-mono text-xs text-muted">{r.order_reference}</span></Td>
            <Td><span className="flex items-center gap-2 whitespace-nowrap"><IsoTag iso={r.country_iso} />{r.location || r.country_name}</span></Td>
            <Td className="text-[13px] whitespace-nowrap">{OS_FAMILY_LABEL[r.os_family]} · {r.cpu_cores} vCPU · {r.ram_gb} GB<span className="block text-xs text-muted">{r.os_name}</span></Td>
            <Td><Paid usd={r.paid_usd} kes={r.paid_amount} /></Td>
            <Td className="whitespace-nowrap"><Expires at={r.expires_at} /></Td>
            <Td><ServiceStatusBadge status={r.service_status} /></Td>
            <Td className="text-right"><ButtonLink href={`/my-services/rdps/${r.id}`} variant="secondary" size="sm">{r.service_status === "active" ? "Connect" : "Details"}</ButtonLink></Td>
          </tr>
        ))}
      </tbody>
    </Table>
  );
}

function MyServices() {
  const router = useRouter();
  const params = useSearchParams();
  const raw = params.get("tab");
  const tab: Tab = raw === "proxies" || raw === "rdps" ? raw : "numbers";

  return (
    <Container className="py-8">
      <PageHeader title="My Services" description="Everything you’ve purchased. Only you can see these services and their access details." />
      <div className="mb-4 flex gap-1 overflow-x-auto border-b border-line" role="tablist">
        {TABS.map(([key, label]) => (
          <button
            key={key}
            role="tab"
            aria-selected={tab === key}
            onClick={() => router.replace(`/my-services?tab=${key}`, { scroll: false })}
            className={cx("-mb-px border-b-2 px-3 py-2 text-sm whitespace-nowrap", tab === key ? "border-accent font-medium text-ink" : "border-transparent text-muted hover:text-ink")}
          >
            {label}
          </button>
        ))}
      </div>
      <Panel padded={false}>
        {tab === "numbers" && <NumbersTab />}
        {tab === "proxies" && <ProxiesTab />}
        {tab === "rdps" && <RDPsTab />}
      </Panel>
    </Container>
  );
}

export default function MyServicesPage() {
  return (
    <RequireAuth>
      <Suspense fallback={<Loading />}>
        <MyServices />
      </Suspense>
    </RequireAuth>
  );
}
