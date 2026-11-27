"use client";

import { useState } from "react";
import { Badge, Button, Container, ErrorText, Field, Input, IsoCode, Loading, PageHeader, Panel, PanelHeader, Table, Td, Th } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { useApi } from "@/lib/use-api";
import type { Country } from "@/lib/types";

export default function AdminCountriesPage() {
  const list = useApi<Country[]>("/api/admin/countries");
  const [form, setForm] = useState({ name: "", iso_code: "", dial_code: "" });
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function add(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      await api("/api/admin/countries", { method: "POST", body: form });
      setForm({ name: "", iso_code: "", dial_code: "" });
      list.reload();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed");
    } finally {
      setBusy(false);
    }
  }

  async function toggle(c: Country) {
    await api(`/api/admin/countries/${c.id}`, { method: "PATCH", body: { is_active: !c.is_active } });
    list.reload();
  }

  async function remove(c: Country) {
    if (!confirm(`Delete ${c.name}?`)) return;
    try {
      await api(`/api/admin/countries/${c.id}`, { method: "DELETE" });
      list.reload();
    } catch (err) {
      alert(err instanceof ApiError ? err.message : "Failed");
    }
  }

  return (
    <Container className="py-8">
      <PageHeader title="Countries" description="Countries numbers can be assigned to. Inactive countries are hidden from customers." />
      <div className="grid gap-6 lg:grid-cols-[1fr_300px]">
        <Panel padded={false}>
          {list.loading && !list.data ? <Loading /> : list.error ? <div className="p-5"><ErrorText>{list.error.message}</ErrorText></div> : (
            <Table>
              <thead><tr><Th>Country</Th><Th>Dial code</Th><Th className="text-right">Available</Th><Th>Status</Th><Th /></tr></thead>
              <tbody>
                {list.data?.map((c) => (
                  <tr key={c.id}>
                    <Td><span className="flex items-center gap-2"><IsoCode iso={c.iso_code} />{c.name}</span></Td>
                    <Td className="font-mono text-[13px]">{c.dial_code}</Td>
                    <Td className="text-right tabular">{c.available_count}</Td>
                    <Td>{c.is_active ? <Badge tone="ok">Active</Badge> : <Badge>Inactive</Badge>}</Td>
                    <Td className="text-right whitespace-nowrap">
                      <Button size="sm" variant="ghost" onClick={() => toggle(c)}>{c.is_active ? "Deactivate" : "Activate"}</Button>
                      <Button size="sm" variant="ghost" className="text-bad" onClick={() => remove(c)}>Delete</Button>
                    </Td>
                  </tr>
                ))}
              </tbody>
            </Table>
          )}
        </Panel>
        <Panel padded={false} className="h-fit">
          <PanelHeader title="Add country" />
          <form onSubmit={add} className="space-y-3 p-5">
            <Field label="Name"><Input required value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} /></Field>
            <Field label="ISO code" hint="Two letters, e.g. KE"><Input required maxLength={2} value={form.iso_code} onChange={(e) => setForm({ ...form, iso_code: e.target.value.toUpperCase() })} /></Field>
            <Field label="Dial code" hint="e.g. +254"><Input required value={form.dial_code} onChange={(e) => setForm({ ...form, dial_code: e.target.value })} /></Field>
            <ErrorText>{error}</ErrorText>
            <Button type="submit" className="w-full" loading={busy}>Add country</Button>
          </form>
        </Panel>
      </div>
    </Container>
  );
}
