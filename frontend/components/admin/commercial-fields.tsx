"use client";

import { Field, Input, Select, Textarea } from "@/components/ui";
import { PRODUCT_STATUS_LABEL } from "@/lib/format";
import type { Country, PriceCurrency, ProductStatus } from "@/lib/types";
import { PriceInput } from "./price-input";
import type { commercialFields } from "./product-table";

type F = ReturnType<typeof commercialFields>;

export function CommercialFields({ f, set, countries, top }: { f: F; set: (k: keyof F, v: string) => void; countries: Country[]; top?: boolean }) {
  if (top) {
    return (
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label="Name"><Input required minLength={3} maxLength={120} value={f.name} onChange={(e) => set("name", e.target.value)} /></Field>
        <Field label="Country">
          <Select required value={f.country_id} onChange={(e) => set("country_id", e.target.value)}>
            <option value="">Select…</option>
            {countries.map((c) => <option key={c.id} value={c.id}>{c.name}{c.is_active ? "" : " (inactive)"}</option>)}
          </Select>
        </Field>
      </div>
    );
  }
  return (
    <>
      <div className="grid gap-4 sm:grid-cols-[1.6fr_1fr_1fr_1fr]">
        <Field label="Price" hint="KES is charged at the current rate"><PriceInput amount={f.price} currency={f.currency} onAmount={(v) => set("price", v)} onCurrency={(v: PriceCurrency) => set("currency", v)} /></Field>
        <Field label="Period (days)"><Input required type="number" min="1" max="3650" value={f.duration_days} onChange={(e) => set("duration_days", e.target.value)} /></Field>
        <Field label="Stock" hint="Empty = unlimited"><Input type="number" min="0" value={f.stock} onChange={(e) => set("stock", e.target.value)} /></Field>
        <Field label="Status">
          <Select value={f.status} onChange={(e) => set("status", e.target.value as ProductStatus)}>
            {Object.entries(PRODUCT_STATUS_LABEL).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </Select>
        </Field>
      </div>
      <Field label="Public description (optional)"><Input maxLength={500} value={f.description} onChange={(e) => set("description", e.target.value)} /></Field>
      <div className="grid gap-4 sm:grid-cols-[160px_1fr]">
        <Field label="Fulfilment provider" hint="manual = admin delivers"><Input value={f.provider} onChange={(e) => set("provider", e.target.value)} /></Field>
        <Field label="Internal notes"><Textarea maxLength={500} value={f.notes} onChange={(e) => set("notes", e.target.value)} /></Field>
      </div>
    </>
  );
}
