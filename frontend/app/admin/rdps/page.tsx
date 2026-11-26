"use client";

import { useState } from "react";
import { CommercialFields } from "@/components/admin/commercial-fields";
import { ProductAdmin, commercialBody, commercialFields } from "@/components/admin/product-table";
import { Button, Checkbox, ErrorText, Field, Input, Select } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { OS_FAMILY_LABEL, gb } from "@/lib/format";
import type { AdminRDPPlan, Country } from "@/lib/types";

function RDPForm({ countries, initial, onDone }: { countries: Country[]; initial?: AdminRDPPlan; onDone: () => void }) {
  const [f, setF] = useState({
    ...commercialFields(initial),
    location: initial?.location || "",
    os_family: initial?.os_family || "windows",
    os_name: initial?.os_name || "Windows Server 2022",
    cpu_cores: initial ? String(initial.cpu_cores) : "2",
    ram_gb: initial ? String(initial.ram_gb) : "4",
    storage_gb: initial ? String(initial.storage_gb) : "80",
    storage_type: initial?.storage_type || "SSD",
    bandwidth_gb: initial?.bandwidth_gb ? String(initial.bandwidth_gb) : "",
  });
  const [admin, setAdmin] = useState(initial ? initial.admin_access : true);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const set = (k: keyof typeof f, v: string) => setF((p) => ({ ...p, [k]: v }));

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError("");
    const body = {
      ...commercialBody(f), location: f.location || null, os_family: f.os_family, os_name: f.os_name, cpu_cores: Number(f.cpu_cores),
      ram_gb: Number(f.ram_gb), storage_gb: Number(f.storage_gb), storage_type: f.storage_type,
      bandwidth_gb: f.bandwidth_gb ? Number(f.bandwidth_gb) : null, admin_access: admin,
    };
    try {
      if (initial) await api(`/api/admin/rdp-plans/${initial.id}`, { method: "PATCH", body });
      else await api("/api/admin/rdp-plans", { method: "POST", body });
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
        <Field label="Location / datacenter"><Input maxLength={80} value={f.location} onChange={(e) => set("location", e.target.value)} /></Field>
        <Field label="OS family">
          <Select value={f.os_family} onChange={(e) => set("os_family", e.target.value)}>
            {Object.entries(OS_FAMILY_LABEL).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </Select>
        </Field>
        <Field label="OS name"><Input required minLength={2} maxLength={80} value={f.os_name} onChange={(e) => set("os_name", e.target.value)} /></Field>
        <Field label="CPU cores"><Input required type="number" min="1" max="256" value={f.cpu_cores} onChange={(e) => set("cpu_cores", e.target.value)} /></Field>
        <Field label="RAM (GB)"><Input required type="number" min="1" max="2048" value={f.ram_gb} onChange={(e) => set("ram_gb", e.target.value)} /></Field>
        <div className="grid grid-cols-[1fr_90px] gap-2">
          <Field label="Storage (GB)"><Input required type="number" min="1" value={f.storage_gb} onChange={(e) => set("storage_gb", e.target.value)} /></Field>
          <Field label="Type">
            <Select value={f.storage_type} onChange={(e) => set("storage_type", e.target.value)}>
              {["SSD", "NVMe", "HDD"].map((t) => <option key={t}>{t}</option>)}
            </Select>
          </Field>
        </div>
        <Field label="Bandwidth (GB)" hint="Empty = unmetered"><Input type="number" min="1" value={f.bandwidth_gb} onChange={(e) => set("bandwidth_gb", e.target.value)} /></Field>
        <div className="flex items-end pb-2"><Checkbox label="Administrator access" checked={admin} onChange={(e) => setAdmin(e.target.checked)} /></div>
      </div>
      <CommercialFields f={f} set={set} countries={countries} />
      <ErrorText>{error}</ErrorText>
      <div className="flex justify-end"><Button type="submit" loading={busy}>{initial ? "Save changes" : "Add plan"}</Button></div>
    </form>
  );
}

export default function AdminRDPsPage() {
  return (
    <ProductAdmin<AdminRDPPlan>
      title="RDP plans"
      description="Manage remote desktop plans, prices, stock and availability."
      endpoint="/api/admin/rdp-plans"
      noun="plan"
      columns="Specs"
      renderSpecs={(r) => (
        <>
          {r.cpu_cores} vCPU · {r.ram_gb} GB · {r.storage_gb} GB {r.storage_type}
          <span className="block text-xs text-muted">{[r.os_name, r.location, gb(r.bandwidth_gb)].filter(Boolean).join(" · ")}</span>
        </>
      )}
      Form={RDPForm}
    />
  );
}
