"use client";

import { useState } from "react";
import { Button, EmptyState, ErrorText, Field, Input, Loading, Panel, PanelHeader, Table, Td, Th, cx } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { credits, kes } from "@/lib/format";
import { useApi } from "@/lib/use-api";
import type { AdminCreditPack, CreditPack } from "@/lib/types";

/** Credit packs customers can buy. KES prices come from the public endpoint so they always match the live rate and fee. */
export function CreditPacks({ version }: { version: number }) {
  const list = useApi<AdminCreditPack[]>("/api/admin/credit-packs");
  const live = useApi<CreditPack[]>(`/api/wallet/packs?v=${version}`);
  const [form, setForm] = useState({ credits: "", label: "", sort_order: "100" });
  const [busy, setBusy] = useState<string>("");
  const [error, setError] = useState("");

  const kesFor = (id: number) => live.data?.find((p) => p.id === id);

  function reload() {
    list.reload();
    live.reload();
  }

  async function run(key: string, fn: () => Promise<unknown>) {
    setBusy(key);
    setError("");
    try {
      await fn();
      reload();
      return true;
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Failed");
      return false;
    } finally {
      setBusy("");
    }
  }

  async function add(e: React.FormEvent) {
    e.preventDefault();
    const ok = await run("add", () =>
      api("/api/admin/credit-packs", {
        method: "POST",
        body: { credits: Math.round(Number(form.credits) * 100), label: form.label.trim() || null, sort_order: Number(form.sort_order) || 100 },
      }),
    );
    if (ok) setForm({ credits: "", label: "", sort_order: "100" });
  }

  return (
    <Panel padded={false} className="mt-6">
      <PanelHeader title="Credit packs" description="What customers can buy on the Credits page. 1 credit = $1. Packs start at $5 and go up in $5 steps. M-Pesa (Palpluss) charges the KES amount at the current rate plus the top-up fee, rounded up to whole shillings." />
      {list.error ? (
        <div className="p-5"><ErrorText>{list.error.message}</ErrorText></div>
      ) : !list.data ? (
        <Loading />
      ) : list.data.length === 0 ? (
        <EmptyState title="No packs">Customers cannot buy credits until at least one pack is added.</EmptyState>
      ) : (
        <Table>
          <thead><tr><Th>Credits</Th><Th>Label</Th><Th className="text-right">Customer pays</Th><Th className="text-right">Order</Th><Th>Status</Th><Th /></tr></thead>
          <tbody>
            {list.data.map((p) => {
              const k = kesFor(p.id);
              return (
                <tr key={p.id} className={cx(!p.is_active && "text-muted")}>
                  <Td className="font-medium tabular">{credits(p.credits)}</Td>
                  <Td className="text-[13px]">{p.label || "—"}</Td>
                  <Td className="text-right tabular whitespace-nowrap text-[13px]">
                    {k ? <>{kes(k.total)}{k.fee_amount > 0 && <span className="block text-xs text-muted">incl. {kes(k.fee_amount)} fee</span>}</> : "—"}
                  </Td>
                  <Td className="text-right tabular text-[13px]">{p.sort_order}</Td>
                  <Td className="text-[13px]">{p.is_active ? "On sale" : "Hidden"}</Td>
                  <Td className="text-right whitespace-nowrap">
                    <Button size="sm" variant="ghost" loading={busy === `t${p.id}`} onClick={() => run(`t${p.id}`, () => api(`/api/admin/credit-packs/${p.id}`, { method: "PATCH", body: { is_active: !p.is_active } }))}>
                      {p.is_active ? "Hide" : "Show"}
                    </Button>
                    <Button
                      size="sm"
                      variant="ghost"
                      loading={busy === `d${p.id}`}
                      onClick={() => confirm(`Delete the ${credits(p.credits)} pack? Packs that were bought are hidden instead.`) && run(`d${p.id}`, () => api(`/api/admin/credit-packs/${p.id}`, { method: "DELETE" }))}
                    >
                      Delete
                    </Button>
                  </Td>
                </tr>
              );
            })}
          </tbody>
        </Table>
      )}
      <form onSubmit={add} className="grid gap-3 border-t border-line p-5 sm:grid-cols-[140px_1fr_100px_auto] sm:items-end">
        <Field label="Credits ($)" hint="$5, $10, $15 …"><Input required type="number" min="5" step="5" value={form.credits} onChange={(e) => setForm({ ...form, credits: e.target.value })} /></Field>
        <Field label="Label (optional)"><Input maxLength={60} value={form.label} placeholder="Most popular" onChange={(e) => setForm({ ...form, label: e.target.value })} /></Field>
        <Field label="Order"><Input type="number" min="0" max="10000" value={form.sort_order} onChange={(e) => setForm({ ...form, sort_order: e.target.value })} /></Field>
        <Button type="submit" variant="secondary" loading={busy === "add"}>Add pack</Button>
      </form>
      {error && <div className="px-5 pb-4"><ErrorText>{error}</ErrorText></div>}
    </Panel>
  );
}
