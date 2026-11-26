"use client";

import { useState } from "react";
import { Modal } from "@/components/modal";
import { ConnectionBadge, NumberStatusBadge } from "@/components/status";
import { Badge, Button, Checkbox, Container, EmptyState, ErrorText, Field, Input, IsoTag, Loading, PageHeader, Pagination, Panel, Select, Table, Td, Textarea, Th } from "@/components/ui";
import { api, ApiError, qs } from "@/lib/api";
import { CONNECTION_LABEL, NUMBER_TYPE_LABEL } from "@/lib/format";
import { useApi } from "@/lib/use-api";
import type { AdminNumber, ConnectionStatus, Country, NumberStatus, NumberType, Page, PriceCurrency } from "@/lib/types";
import { PriceInput } from "@/components/admin/price-input";
import { ListedPrice } from "@/components/price";

type FormState = {
  number: string;
  country_id: string;
  number_type: NumberType;
  sms_capable: boolean;
  voice_capable: boolean;
  price: string; // major units in the form
  currency: PriceCurrency;
  billing_period_days: string;
  status: NumberStatus;
  connection_status: ConnectionStatus;
  provider: string;
  provider_number_id: string;
  notes: string;
};

const empty: FormState = {
  number: "", country_id: "", number_type: "mobile", sms_capable: true, voice_capable: false, price: "", currency: "KES", billing_period_days: "30",
  status: "available", connection_status: "not_connected", provider: "manual", provider_number_id: "", notes: "",
};

function NumberForm({ countries, initial, onDone }: { countries: Country[]; initial?: AdminNumber; onDone: () => void }) {
  const [f, setF] = useState<FormState>(
    initial
      ? {
          number: initial.number, country_id: String(initial.country.id), number_type: initial.number_type, sms_capable: initial.sms_capable,
          voice_capable: initial.voice_capable, price: String(initial.price / 100), currency: initial.currency, billing_period_days: initial.billing_period_days ? String(initial.billing_period_days) : "",
          status: initial.status, connection_status: initial.connection_status, provider: initial.provider, provider_number_id: initial.provider_number_id || "", notes: initial.notes || "",
        }
      : { ...empty, country_id: countries[0] ? String(countries[0].id) : "" },
  );
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const held = initial && (initial.status === "reserved" || initial.status === "assigned");
  const set = <K extends keyof FormState>(k: K, v: FormState[K]) => setF((p) => ({ ...p, [k]: v }));
  const country = countries.find((c) => String(c.id) === f.country_id);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError("");
    const body: Record<string, unknown> = {
      country_id: Number(f.country_id), number_type: f.number_type, sms_capable: f.sms_capable, voice_capable: f.voice_capable,
      price: Math.round(Number(f.price) * 100), currency: f.currency, billing_period_days: f.billing_period_days ? Number(f.billing_period_days) : null,
      provider: f.provider || "manual", provider_number_id: f.provider_number_id || null, notes: f.notes || null,
    };
    if (!held) body.status = f.status;
    if (initial?.status === "assigned") body.connection_status = f.connection_status;
    try {
      if (initial) await api(`/api/admin/numbers/${initial.id}`, { method: "PATCH", body });
      else await api("/api/admin/numbers", { method: "POST", body: { ...body, number: f.number } });
      onDone();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Save failed");
      setBusy(false);
    }
  }

  return (
    <form onSubmit={submit} className="space-y-4">
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label="Phone number (E.164)" hint={country ? `Must start with ${country.dial_code}` : undefined}>
          <Input required disabled={!!initial} value={f.number} placeholder={country ? `${country.dial_code}…` : "+254…"} onChange={(e) => set("number", e.target.value)} />
        </Field>
        <Field label="Country">
          <Select required value={f.country_id} onChange={(e) => set("country_id", e.target.value)}>
            {countries.map((c) => <option key={c.id} value={c.id}>{c.name} ({c.dial_code}){c.is_active ? "" : " — inactive"}</option>)}
          </Select>
        </Field>
        <Field label="Price" hint="KES is charged at the current rate">
          <PriceInput amount={f.price} currency={f.currency} onAmount={(v) => set("price", v)} onCurrency={(v) => set("currency", v)} />
        </Field>
        <Field label="Billing period (days)" hint="Leave empty for no expiry.">
          <Input type="number" min="1" max="3650" value={f.billing_period_days} onChange={(e) => set("billing_period_days", e.target.value)} />
        </Field>
        <Field label="Type">
          <Select value={f.number_type} onChange={(e) => set("number_type", e.target.value as NumberType)}>
            {Object.entries(NUMBER_TYPE_LABEL).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </Select>
        </Field>
        <Field label="Availability" hint={held ? "Held by an order — change it from the order." : undefined}>
          <Select value={f.status} disabled={held} onChange={(e) => set("status", e.target.value as NumberStatus)}>
            {held && <option value={f.status}>{f.status}</option>}
            <option value="available">Available (listed)</option>
            <option value="inactive">Inactive (hidden)</option>
            {initial && <option value="retired">Retired</option>}
          </Select>
        </Field>
      </div>
      <div className="flex gap-6">
        <Checkbox label="SMS capable" checked={f.sms_capable} onChange={(e) => set("sms_capable", e.target.checked)} />
        <Checkbox label="Voice capable" checked={f.voice_capable} onChange={(e) => set("voice_capable", e.target.checked)} />
      </div>
      {initial?.status === "assigned" && (
        <Field label="Telecom connection" hint="Mark connected only when the line is genuinely live on a carrier. Customer features also require a configured provider.">
          <Select value={f.connection_status} onChange={(e) => set("connection_status", e.target.value as ConnectionStatus)}>
            {Object.entries(CONNECTION_LABEL).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </Select>
        </Field>
      )}
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label="Provider"><Input value={f.provider} onChange={(e) => set("provider", e.target.value)} /></Field>
        <Field label="Provider number ID"><Input value={f.provider_number_id} onChange={(e) => set("provider_number_id", e.target.value)} /></Field>
      </div>
      <Field label="Internal notes"><Textarea value={f.notes} maxLength={500} onChange={(e) => set("notes", e.target.value)} /></Field>
      <ErrorText>{error}</ErrorText>
      <div className="flex justify-end gap-2">
        <Button type="submit" loading={busy}>{initial ? "Save changes" : "Add number"}</Button>
      </div>
    </form>
  );
}

export default function AdminNumbersPage() {
  const [q, setQ] = useState("");
  const [status, setStatus] = useState("");
  const [countryId, setCountryId] = useState("");
  const [page, setPage] = useState(1);
  const [editing, setEditing] = useState<AdminNumber | "new" | null>(null);
  const countries = useApi<Country[]>("/api/admin/countries");
  const list = useApi<Page<AdminNumber>>(`/api/admin/numbers${qs({ q, status, country_id: countryId, page, page_size: 50 })}`);

  async function remove(n: AdminNumber) {
    if (!confirm(`Remove ${n.number}? Numbers with order history are retired instead.`)) return;
    try {
      const r = await api<{ detail: string }>(`/api/admin/numbers/${n.id}`, { method: "DELETE" });
      alert(r.detail);
      list.reload();
    } catch (e) {
      alert(e instanceof ApiError ? e.message : "Failed");
    }
  }

  return (
    <Container className="py-8">
      <PageHeader title="Numbers" description="Manage inventory, prices, countries and availability." action={<Button size="sm" onClick={() => setEditing("new")} disabled={!countries.data?.length}>Add number</Button>} />
      <div className="mb-3 grid gap-2 sm:grid-cols-[1fr_200px_180px]">
        <Input placeholder="Search digits" value={q} onChange={(e) => { setQ(e.target.value); setPage(1); }} />
        <Select value={countryId} onChange={(e) => { setCountryId(e.target.value); setPage(1); }}>
          <option value="">All countries</option>
          {countries.data?.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
        </Select>
        <Select value={status} onChange={(e) => { setStatus(e.target.value); setPage(1); }}>
          <option value="">All statuses</option>
          {["available", "reserved", "assigned", "inactive", "retired"].map((s) => <option key={s} value={s}>{s}</option>)}
        </Select>
      </div>
      <Panel padded={false}>
        {list.error && <div className="p-5"><ErrorText>{list.error.message}</ErrorText></div>}
        {list.loading && !list.data ? <Loading /> : list.data?.items.length === 0 ? <EmptyState title="No numbers found" /> : list.data && (
          <>
            <Table>
              <thead><tr><Th>Number</Th><Th>Country</Th><Th>Type</Th><Th className="text-right">Price</Th><Th>Status</Th><Th>Owner</Th><Th>Source</Th><Th /></tr></thead>
              <tbody>
                {list.data.items.map((n) => (
                  <tr key={n.id}>
                    <Td className="font-mono text-[13px] whitespace-nowrap">{n.number}</Td>
                    <Td><span className="flex items-center gap-2 whitespace-nowrap"><IsoTag iso={n.country.iso_code} />{n.country.name}</span></Td>
                    <Td className="text-[13px]">{NUMBER_TYPE_LABEL[n.number_type]}<span className="block text-xs text-muted">{[n.sms_capable && "SMS", n.voice_capable && "Voice"].filter(Boolean).join(" · ")}</span></Td>
                    <Td className="whitespace-nowrap"><ListedPrice p={n} /></Td>
                    <Td><div className="flex flex-col items-start gap-1"><NumberStatusBadge status={n.status} />{n.status === "assigned" && <ConnectionBadge status={n.connection_status} />}</div></Td>
                    <Td className="text-[13px] text-muted">{n.owner_email || "—"}</Td>
                    <Td>{n.is_seeded ? <Badge tone="warn">Seeded</Badge> : <span className="text-[13px] text-muted">{n.provider}</span>}</Td>
                    <Td className="text-right whitespace-nowrap">
                      <Button size="sm" variant="ghost" onClick={() => setEditing(n)}>Edit</Button>
                      <Button size="sm" variant="ghost" className="text-bad" onClick={() => remove(n)}>Remove</Button>
                    </Td>
                  </tr>
                ))}
              </tbody>
            </Table>
            <Pagination page={page} pageSize={50} total={list.data.total} onPage={setPage} />
          </>
        )}
      </Panel>
      {editing && countries.data && (
        <Modal wide title={editing === "new" ? "Add number" : `Edit ${editing.number}`} onClose={() => setEditing(null)}>
          <NumberForm countries={countries.data} initial={editing === "new" ? undefined : editing} onDone={() => { setEditing(null); list.reload(); }} />
        </Modal>
      )}
    </Container>
  );
}
