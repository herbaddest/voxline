"use client";

import { ListedPrice } from "@/components/price";
import { useState, type ReactNode } from "react";
import { Modal } from "@/components/modal";
import { ProductStatusBadge } from "@/components/status";
import { Badge, Button, Container, EmptyState, ErrorText, Input, IsoCode, Loading, PageHeader, Pagination, Panel, Select, Table, Td, Th } from "@/components/ui";
import { api, ApiError, qs } from "@/lib/api";
import { PRODUCT_STATUS_LABEL, duration } from "@/lib/format";
import { useApi } from "@/lib/use-api";
import type { Country, Page, ProductStatus, PriceCurrency } from "@/lib/types";

type Row = { id: number; name: string; country: Country; price: number; currency: string; price_usd: number; price_kes: number; duration_days: number; stock: number | null; status: ProductStatus; is_seeded: boolean; provider: string };

/** Shared admin table for stock-tracked products (proxy products, RDP plans). */
export function ProductAdmin<T extends Row>({
  title, description, endpoint, noun, columns, renderSpecs, Form,
}: {
  title: string;
  description: string;
  endpoint: string;
  noun: string;
  columns: string;
  renderSpecs: (row: T) => ReactNode;
  Form: (props: { countries: Country[]; initial?: T; onDone: () => void }) => ReactNode;
}) {
  const [q, setQ] = useState("");
  const [status, setStatus] = useState("");
  const [countryId, setCountryId] = useState("");
  const [page, setPage] = useState(1);
  const [editing, setEditing] = useState<T | "new" | null>(null);
  const countries = useApi<Country[]>("/api/admin/countries");
  const list = useApi<Page<T>>(`${endpoint}${qs({ q, status, country_id: countryId, page, page_size: 50 })}`);

  async function remove(row: T) {
    if (!confirm(`Remove “${row.name}”? Items with order history are archived instead.`)) return;
    try {
      const r = await api<{ detail: string }>(`${endpoint}/${row.id}`, { method: "DELETE" });
      alert(r.detail);
      list.reload();
    } catch (e) {
      alert(e instanceof ApiError ? e.message : "Failed");
    }
  }

  async function quickStatus(row: T, next: ProductStatus) {
    try {
      await api(`${endpoint}/${row.id}`, { method: "PATCH", body: { status: next } });
      list.reload();
    } catch (e) {
      alert(e instanceof ApiError ? e.message : "Failed");
    }
  }

  return (
    <Container className="py-8">
      <PageHeader title={title} description={description} action={<Button size="sm" onClick={() => setEditing("new")} disabled={!countries.data?.length}>Add {noun}</Button>} />
      <div className="mb-3 grid gap-2 sm:grid-cols-[1fr_200px_180px]">
        <Input placeholder="Search name or location" value={q} onChange={(e) => { setQ(e.target.value); setPage(1); }} />
        <Select value={countryId} onChange={(e) => { setCountryId(e.target.value); setPage(1); }}>
          <option value="">All countries</option>
          {countries.data?.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
        </Select>
        <Select value={status} onChange={(e) => { setStatus(e.target.value); setPage(1); }}>
          <option value="">All statuses</option>
          {Object.entries(PRODUCT_STATUS_LABEL).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
        </Select>
      </div>
      <Panel padded={false}>
        {list.error && <div className="p-5"><ErrorText>{list.error.message}</ErrorText></div>}
        {list.loading && !list.data ? <Loading /> : list.data?.items.length === 0 ? <EmptyState title={`No ${noun}s found`} /> : list.data && (
          <>
            <Table>
              <thead><tr><Th>Name</Th><Th>Country</Th><Th>{columns}</Th><Th className="text-right">Price</Th><Th className="text-right">Stock</Th><Th>Status</Th><Th>Source</Th><Th /></tr></thead>
              <tbody>
                {list.data.items.map((row) => (
                  <tr key={row.id}>
                    <Td className="font-medium">{row.name}</Td>
                    <Td><span className="flex items-center gap-2 whitespace-nowrap"><IsoCode iso={row.country.iso_code} />{row.country.name}</span></Td>
                    <Td className="text-[13px]">{renderSpecs(row)}</Td>
                    <Td className="whitespace-nowrap"><ListedPrice p={row} /><span className="block text-right text-[11px] text-muted">{duration(row.duration_days)}</span></Td>
                    <Td className={`text-right tabular ${row.stock === 0 ? "text-bad" : ""}`}>{row.stock ?? "∞"}</Td>
                    <Td><ProductStatusBadge status={row.status} /></Td>
                    <Td>{row.is_seeded ? <Badge tone="warn">Seeded</Badge> : <span className="text-[13px] text-muted">{row.provider}</span>}</Td>
                    <Td className="text-right whitespace-nowrap">
                      {row.status === "active" && <Button size="sm" variant="ghost" onClick={() => quickStatus(row, "inactive")}>Hide</Button>}
                      {row.status !== "active" && <Button size="sm" variant="ghost" onClick={() => quickStatus(row, "active")}>List</Button>}
                      <Button size="sm" variant="ghost" onClick={() => setEditing(row)}>Edit</Button>
                      <Button size="sm" variant="ghost" className="text-bad" onClick={() => remove(row)}>Remove</Button>
                    </Td>
                  </tr>
                ))}
              </tbody>
            </Table>
            <Pagination page={page} pageSize={50} total={list.data.total} onPage={setPage} />
          </>
        )}
      </Panel>
      <p className="mt-3 text-xs text-muted">Price and spec changes apply to new orders only; existing orders keep the terms they were bought with.</p>
      {editing && countries.data && (
        <Modal wide title={editing === "new" ? `Add ${noun}` : `Edit ${editing.name}`} onClose={() => setEditing(null)}>
          <Form countries={countries.data} initial={editing === "new" ? undefined : editing} onDone={() => { setEditing(null); list.reload(); }} />
        </Modal>
      )}
    </Container>
  );
}

/** Converts the shared commercial fields between API shape and form strings. */
export function commercialFields(initial?: Row & { description?: string | null; notes?: string | null }) {
  return {
    name: initial?.name || "",
    country_id: initial ? String(initial.country.id) : "",
    price: initial ? String(initial.price / 100) : "",
    currency: (initial?.currency || "USD") as PriceCurrency,
    duration_days: initial ? String(initial.duration_days) : "30",
    stock: initial?.stock === null || initial?.stock === undefined ? "" : String(initial.stock),
    status: (initial?.status || "active") as ProductStatus,
    description: initial?.description || "",
    notes: initial?.notes || "",
    provider: initial?.provider || "manual",
  };
}

export function commercialBody(f: ReturnType<typeof commercialFields>) {
  return {
    name: f.name, country_id: Number(f.country_id), price: Math.round(Number(f.price) * 100), currency: f.currency, duration_days: Number(f.duration_days),
    stock: f.stock === "" ? null : Number(f.stock), status: f.status, description: f.description || null, notes: f.notes || null,
    provider: f.provider || "manual",
  };
}
