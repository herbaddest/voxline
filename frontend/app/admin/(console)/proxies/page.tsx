"use client";

import { useState } from "react";
import { CommercialFields } from "@/components/admin/commercial-fields";
import { ProductAdmin, commercialBody, commercialFields } from "@/components/admin/product-table";
import { Button, ErrorText, Field, Input, Select } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { AUTH_LABEL, IP_TYPE_LABEL, IP_VERSION_LABEL, IPV6_NOTE, PROTOCOL_LABEL, ROTATION_LABEL, gb } from "@/lib/format";
import type { AdminProxyProduct, Country } from "@/lib/types";

function ProxyForm({ countries, initial, onDone }: { countries: Country[]; initial?: AdminProxyProduct; onDone: () => void }) {
  const [f, setF] = useState({
    ...commercialFields(initial),
    city: initial?.city || "",
    protocol: initial?.protocol || "http",
    ip_type: initial?.ip_type || "datacenter",
    ip_version: initial?.ip_version || "ipv4",
    auth_method: initial?.auth_method || "user_pass",
    rotation: initial?.rotation || "static",
    bandwidth_gb: initial?.bandwidth_gb ? String(initial.bandwidth_gb) : "",
  });
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const set = (k: keyof typeof f, v: string) => setF((p) => ({ ...p, [k]: v }));

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError("");
    const body = {
      ...commercialBody(f), city: f.city || null, protocol: f.protocol, ip_type: f.ip_type, ip_version: f.ip_version, auth_method: f.auth_method, rotation: f.rotation,
      bandwidth_gb: f.bandwidth_gb ? Number(f.bandwidth_gb) : null,
    };
    try {
      if (initial) await api(`/api/admin/proxy-products/${initial.id}`, { method: "PATCH", body });
      else await api("/api/admin/proxy-products", { method: "POST", body });
      onDone();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Save failed");
      setBusy(false);
    }
  }

  return (
    <form onSubmit={submit} className="space-y-4">
      <CommercialFields f={f} set={set} countries={countries} top />
      <div className="grid gap-4 sm:grid-cols-3">
        <Field label="City (optional)" hint="Leave empty to show only the country"><Input maxLength={80} value={f.city} onChange={(e) => set("city", e.target.value)} /></Field>
        <Field label="Protocol">
          <Select value={f.protocol} onChange={(e) => set("protocol", e.target.value)}>
            {Object.entries(PROTOCOL_LABEL).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </Select>
        </Field>
        <Field label="IP type">
          <Select value={f.ip_type} onChange={(e) => set("ip_type", e.target.value)}>
            {Object.entries(IP_TYPE_LABEL).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </Select>
        </Field>
        <Field label="IP version" hint="Every proxy is at least $8.00">
          <Select value={f.ip_version} onChange={(e) => set("ip_version", e.target.value)}>
            {Object.entries(IP_VERSION_LABEL).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </Select>
        </Field>
        <Field label="Authentication">
          <Select value={f.auth_method} onChange={(e) => set("auth_method", e.target.value)}>
            {Object.entries(AUTH_LABEL).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </Select>
        </Field>
        <Field label="Rotation">
          <Select value={f.rotation} onChange={(e) => set("rotation", e.target.value)}>
            {Object.entries(ROTATION_LABEL).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </Select>
        </Field>
        <Field label="Bandwidth (GB)" hint="Empty = unmetered"><Input type="number" min="1" value={f.bandwidth_gb} onChange={(e) => set("bandwidth_gb", e.target.value)} /></Field>
      </div>
      {f.ip_version === "ipv6" && <p className="text-xs text-muted">Customers see: {IPV6_NOTE}</p>}
      <CommercialFields f={f} set={set} countries={countries} />
      <ErrorText>{error}</ErrorText>
      <div className="flex justify-end"><Button type="submit" loading={busy}>{initial ? "Save changes" : "Add product"}</Button></div>
    </form>
  );
}

export default function AdminProxiesPage() {
  return (
    <ProductAdmin<AdminProxyProduct>
      title="Proxy products"
      description="Manage proxy listings, prices, stock and availability."
      endpoint="/api/admin/proxy-products"
      noun="product"
      columns="Specs"
      renderSpecs={(p) => (
        <>
          {PROTOCOL_LABEL[p.protocol]} · {IP_TYPE_LABEL[p.ip_type]} · {IP_VERSION_LABEL[p.ip_version]}
          <span className="block text-xs text-muted">{[p.city, ROTATION_LABEL[p.rotation], gb(p.bandwidth_gb)].filter(Boolean).join(" · ")}</span>
        </>
      )}
      Form={ProxyForm}
    />
  );
}
