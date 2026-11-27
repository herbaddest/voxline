"use client";

import { useState } from "react";
import { Modal } from "@/components/modal";
import { Badge, Button, Checkbox, Container, EmptyState, ErrorText, Field, Input, IsoCode, Loading, Notice, PageHeader, Panel, Select, Table, Td, Th } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { usd } from "@/lib/format";
import { useApi } from "@/lib/use-api";
import type { AdminNumberService, Country, PriceRow } from "@/lib/types";

type Prices = { activation_price: string; rental_7d_price: string; rental_30d_price: string };
const FIELDS: [keyof Prices, string][] = [
  ["activation_price", "Activation"],
  ["rental_7d_price", "7-day rental"],
  ["rental_30d_price", "30-day rental"],
];
const noPrices: Prices = { activation_price: "", rental_7d_price: "", rental_30d_price: "" };

const toForm = (r: PriceRow | null | undefined): Prices =>
  r
    ? {
        activation_price: r.activation_price !== null ? String(r.activation_price / 100) : "",
        rental_7d_price: r.rental_7d_price !== null ? String(r.rental_7d_price / 100) : "",
        rental_30d_price: r.rental_30d_price !== null ? String(r.rental_30d_price / 100) : "",
      }
    : noPrices;

const toBody = (p: Prices) =>
  Object.fromEntries(FIELDS.map(([k]) => [k, p[k].trim() === "" ? null : Math.round(Number(p[k]) * 100)]));

function cents(v: number | null, fallback?: number | null) {
  if (v !== null) return <span className="tabular">{usd(v)}</span>;
  if (fallback !== undefined && fallback !== null) return <span className="text-xs text-muted">default</span>;
  return <span className="text-xs text-muted">not offered</span>;
}

function PriceInputs({ value, onChange, placeholder }: { value: Prices; onChange: (p: Prices) => void; placeholder?: Prices }) {
  return (
    <div className="grid gap-3 sm:grid-cols-3">
      {FIELDS.map(([k, label]) => (
        <Field key={k} label={`${label} (USD)`}>
          <Input
            type="number"
            min="0.01"
            step="0.01"
            value={value[k]}
            placeholder={placeholder?.[k] ? `${placeholder[k]} (default)` : "Not offered"}
            onChange={(e) => onChange({ ...value, [k]: e.target.value })}
          />
        </Field>
      ))}
    </div>
  );
}

/* ---------------------------------------------------------------- service details */
function ServiceForm({ initial, onDone }: { initial?: AdminNumberService; onDone: () => void }) {
  const [f, setF] = useState({
    slug: initial?.slug ?? "",
    name: initial?.name ?? "",
    description: initial?.description ?? "",
    match_keywords: initial?.match_keywords ?? "",
    is_general: initial?.is_general ?? false,
    is_active: initial?.is_active ?? true,
    sort_order: String(initial?.sort_order ?? 100),
  });
  const [prices, setPrices] = useState<Prices>(noPrices);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError("");
    const body = {
      name: f.name, description: f.description || null, match_keywords: f.match_keywords || null, is_general: f.is_general,
      is_active: f.is_active, sort_order: Number(f.sort_order) || 0,
    };
    try {
      if (initial) await api(`/api/admin/number-services/${initial.id}`, { method: "PATCH", body });
      else await api("/api/admin/number-services", { method: "POST", body: { ...body, slug: f.slug, default_prices: { currency: "USD", ...toBody(prices) } } });
      onDone();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Save failed");
      setBusy(false);
    }
  }

  return (
    <form onSubmit={submit} className="space-y-4">
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label="Name"><Input required value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} placeholder="WhatsApp" /></Field>
        <Field label="Slug" hint="Used in links, e.g. /numbers/whatsapp. Cannot be changed later.">
          <Input required disabled={!!initial} value={f.slug} pattern="[a-z0-9][a-z0-9\-]{1,38}[a-z0-9]" onChange={(e) => setF({ ...f, slug: e.target.value.toLowerCase() })} placeholder="whatsapp" />
        </Field>
        <Field label="Message keywords" hint="Comma-separated. Messages whose sender or text contains one are shown for this service.">
          <Input value={f.match_keywords} onChange={(e) => setF({ ...f, match_keywords: e.target.value })} placeholder="whatsapp" disabled={f.is_general} />
        </Field>
        <Field label="Sort order" hint="Lower comes first.">
          <Input type="number" min="0" max="10000" value={f.sort_order} onChange={(e) => setF({ ...f, sort_order: e.target.value })} />
        </Field>
      </div>
      <Field label="Short description (optional)">
        <Input value={f.description} maxLength={255} onChange={(e) => setF({ ...f, description: e.target.value })} />
      </Field>
      <div className="flex flex-wrap gap-6">
        <Checkbox label="General use (receives from any sender, $10 minimum)" checked={f.is_general} onChange={(e) => setF({ ...f, is_general: e.target.checked })} />
        <Checkbox label="Listed for customers" checked={f.is_active} onChange={(e) => setF({ ...f, is_active: e.target.checked })} />
      </div>
      {!initial && (
        <div>
          <p className="mb-2 text-[13px] font-medium">Default prices (all countries)</p>
          <PriceInputs value={prices} onChange={setPrices} />
          <p className="mt-1.5 text-xs text-muted">Leave a field empty if that option is not sold. You can add country prices afterwards.</p>
        </div>
      )}
      <ErrorText>{error}</ErrorText>
      <div className="flex justify-end">
        <Button type="submit" loading={busy}>{initial ? "Save changes" : "Add service"}</Button>
      </div>
    </form>
  );
}

/* ---------------------------------------------------------------- price matrix */
function PriceMatrix({ service, countries, onChange }: { service: AdminNumberService; countries: Country[]; onChange: (s: AdminNumberService) => void }) {
  const [def, setDef] = useState<Prices>(toForm(service.default));
  const [countryId, setCountryId] = useState("");
  const [row, setRow] = useState<Prices>(noPrices);
  const [sold, setSold] = useState(true);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState<"" | "default" | "country">("");
  const defForm = toForm(service.default);

  function pick(id: string) {
    setCountryId(id);
    const existing = service.overrides.find((o) => String(o.country?.id) === id);
    setRow(toForm(existing));
    setSold(existing ? existing.is_active : true);
  }

  async function run(kind: "default" | "country", fn: () => Promise<AdminNumberService>) {
    setBusy(kind);
    setError("");
    try {
      onChange(await fn());
      if (kind === "country") {
        setCountryId("");
        setRow(noPrices);
        setSold(true);
      }
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Save failed");
    } finally {
      setBusy("");
    }
  }

  return (
    <div className="space-y-6">
      <p className="text-[13px] text-muted">
        Prices are in USD; customers pay the KES equivalent at the current rate. The minimum for this service is ${service.min_price_usd}. An empty
        country field uses the default.
      </p>
      <section>
        <p className="mb-2 text-sm font-medium">Default (every country)</p>
        <PriceInputs value={def} onChange={setDef} />
        <div className="mt-2 flex justify-end">
          <Button size="sm" loading={busy === "default"} disabled={!!busy}
            onClick={() => run("default", () => api(`/api/admin/number-services/${service.id}/prices/default`, { method: "PUT", body: { currency: "USD", ...toBody(def) } }))}>
            Save default prices
          </Button>
        </div>
      </section>

      <section>
        <p className="mb-2 text-sm font-medium">Country prices</p>
        {service.overrides.length > 0 ? (
          <div className="rounded border border-line">
            <Table>
              <thead><tr><Th>Country</Th><Th>Activation</Th><Th>7 days</Th><Th>30 days</Th><Th /></tr></thead>
              <tbody>
                {service.overrides.map((o) => (
                  <tr key={o.id}>
                    <Td><span className="flex items-center gap-2 whitespace-nowrap"><IsoCode iso={o.country?.iso_code} />{o.country?.name}</span></Td>
                    {o.is_active ? (
                      <>
                        <Td>{cents(o.activation_price, service.default?.activation_price)}</Td>
                        <Td>{cents(o.rental_7d_price, service.default?.rental_7d_price)}</Td>
                        <Td>{cents(o.rental_30d_price, service.default?.rental_30d_price)}</Td>
                      </>
                    ) : (
                      <Td className="text-[13px] text-muted"><span className="block">Not sold here</span></Td>
                    )}
                    {!o.is_active && <><Td /><Td /></>}
                    <Td className="text-right whitespace-nowrap">
                      <Button size="sm" variant="ghost" onClick={() => pick(String(o.country?.id))}>Edit</Button>
                      <Button size="sm" variant="ghost" className="text-bad" disabled={!!busy}
                        onClick={() => run("country", () => api(`/api/admin/number-services/${service.id}/prices/${o.country?.id}`, { method: "DELETE" }))}>
                        Remove
                      </Button>
                    </Td>
                  </tr>
                ))}
              </tbody>
            </Table>
          </div>
        ) : (
          <p className="text-[13px] text-muted">No country prices. The default applies everywhere.</p>
        )}

        <div className="mt-3 rounded border border-line bg-[#fbfaf8] p-4">
          <Field label="Country">
            <Select value={countryId} onChange={(e) => pick(e.target.value)}>
              <option value="">Choose a country…</option>
              {countries.map((c) => <option key={c.id} value={c.id}>{c.name}{service.overrides.some((o) => o.country?.id === c.id) ? " (has prices)" : ""}</option>)}
            </Select>
          </Field>
          {countryId && (
            <div className="mt-3 space-y-3">
              <Checkbox label="Sold in this country" checked={sold} onChange={(e) => setSold(e.target.checked)} />
              {sold && <PriceInputs value={row} onChange={setRow} placeholder={defForm} />}
              <div className="flex justify-end">
                <Button size="sm" loading={busy === "country"} disabled={!!busy}
                  onClick={() => run("country", () => api(`/api/admin/number-services/${service.id}/prices/${countryId}`, { method: "PUT", body: { currency: "USD", is_active: sold, ...(sold ? toBody(row) : toBody(noPrices)) } }))}>
                  Save country prices
                </Button>
              </div>
            </div>
          )}
        </div>
      </section>
      <ErrorText>{error}</ErrorText>
    </div>
  );
}

/* ---------------------------------------------------------------- page */
export default function AdminNumberServicesPage() {
  const list = useApi<AdminNumberService[]>("/api/admin/number-services");
  const countries = useApi<Country[]>("/api/admin/countries");
  const [editing, setEditing] = useState<AdminNumberService | "new" | null>(null);
  const [pricing, setPricing] = useState<AdminNumberService | null>(null);

  async function remove(s: AdminNumberService) {
    if (!confirm(`Delete ${s.name}? Services with orders can only be unlisted.`)) return;
    try {
      await api(`/api/admin/number-services/${s.id}`, { method: "DELETE" });
      list.reload();
    } catch (e) {
      alert(e instanceof ApiError ? e.message : "Failed");
    }
  }

  return (
    <Container className="py-8">
      <PageHeader
        title="Number services"
        description="What numbers are sold for, and their prices per country. Customers pick a service and country; a free line is assigned."
        action={<Button size="sm" onClick={() => setEditing("new")}>Add service</Button>}
      />
      <Notice tone="neutral" className="mb-4">
        Activation holds a line for one code and refunds automatically if none arrives. Rentals keep the line for 7 or 30 days. Voice-call
        delivery costs the same as SMS and uses voice-capable lines. A line is never assigned twice for the same service.
      </Notice>
      <Panel padded={false}>
        {list.error && <div className="p-5"><ErrorText>{list.error.message}</ErrorText></div>}
        {list.loading && !list.data ? <Loading /> : list.data?.length === 0 ? <EmptyState title="No services yet" /> : list.data && (
          <Table>
            <thead>
              <tr><Th>Service</Th><Th>Activation</Th><Th>7-day rental</Th><Th>30-day rental</Th><Th>Country prices</Th><Th>Orders</Th><Th /></tr>
            </thead>
            <tbody>
              {list.data.map((s) => (
                <tr key={s.id}>
                  <Td>
                    <span className="flex flex-wrap items-center gap-1.5">
                      <span className="font-medium">{s.name}</span>
                      {s.is_general && <Badge tone="accent">General use</Badge>}
                      {!s.is_active && <Badge>Unlisted</Badge>}
                      {s.is_seeded && <Badge tone="warn">Seeded</Badge>}
                    </span>
                    <span className="block font-mono text-xs text-muted">{s.slug} · min ${s.min_price_usd}</span>
                  </Td>
                  <Td>{cents(s.default?.activation_price ?? null)}</Td>
                  <Td>{cents(s.default?.rental_7d_price ?? null)}</Td>
                  <Td>{cents(s.default?.rental_30d_price ?? null)}</Td>
                  <Td className="text-[13px]">{s.overrides.length || <span className="text-muted">—</span>}</Td>
                  <Td className="text-[13px] tabular">{s.orders_count}</Td>
                  <Td className="text-right whitespace-nowrap">
                    <Button size="sm" variant="secondary" onClick={() => setPricing(s)}>Prices</Button>
                    <Button size="sm" variant="ghost" onClick={() => setEditing(s)}>Edit</Button>
                    {s.orders_count === 0 && <Button size="sm" variant="ghost" className="text-bad" onClick={() => remove(s)}>Delete</Button>}
                  </Td>
                </tr>
              ))}
            </tbody>
          </Table>
        )}
      </Panel>
      {editing && (
        <Modal wide title={editing === "new" ? "Add number service" : `Edit ${editing.name}`} onClose={() => setEditing(null)}>
          <ServiceForm initial={editing === "new" ? undefined : editing} onDone={() => { setEditing(null); list.reload(); }} />
        </Modal>
      )}
      {pricing && countries.data && (
        <Modal wide title={`${pricing.name} prices`} onClose={() => { setPricing(null); list.reload(); }}>
          <PriceMatrix service={pricing} countries={countries.data} onChange={setPricing} />
        </Modal>
      )}
    </Container>
  );
}
