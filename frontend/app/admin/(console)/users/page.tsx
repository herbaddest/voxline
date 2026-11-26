"use client";

import { useState } from "react";
import { Modal } from "@/components/modal";
import { Badge, Button, Container, Dl, EmptyState, ErrorText, Field, Input, Loading, PageHeader, Pagination, Panel, Select, Table, Td, Th } from "@/components/ui";
import { api, ApiError, qs } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { date, money, relative } from "@/lib/format";
import { useApi } from "@/lib/use-api";
import type { AdminUser, Page, PaymentConfig } from "@/lib/types";

function ManageUser({ u, onDone, isSelf }: { u: AdminUser; onDone: () => void; isSelf: boolean }) {
  const cfg = useApi<PaymentConfig>("/api/payments/config");
  const [adj, setAdj] = useState({ entry_type: "credit", amount: "", description: "" });
  const [error, setError] = useState("");
  const [busy, setBusy] = useState("");

  async function patch(body: object, key: string) {
    setBusy(key);
    setError("");
    try {
      await api(`/api/admin/users/${u.id}`, { method: "PATCH", body });
      onDone();
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Failed");
      setBusy("");
    }
  }

  async function adjust(e: React.FormEvent) {
    e.preventDefault();
    if (!confirm("Apply this wallet adjustment? It is recorded in the ledger.")) return;
    setBusy("adj");
    setError("");
    try {
      await api(`/api/admin/users/${u.id}/wallet-adjustment`, { method: "POST", body: { ...adj, amount: Math.round(Number(adj.amount) * 100) } });
      onDone();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed");
      setBusy("");
    }
  }

  return (
    <div className="space-y-5">
      <Dl items={[
        ["Email", u.email], ["Phone", u.phone || "—"], ["Joined", date(u.created_at)], ["Last sign-in", relative(u.last_login_at)],
        ["Wallet", cfg.data ? money(u.wallet_balance, cfg.data.currency) : u.wallet_balance], ["Active numbers", u.numbers_count], ["Active proxies", u.proxies_count], ["Active RDPs", u.rdps_count], ["Orders", u.orders_count],
      ]} />
      <div className="flex flex-wrap gap-2 border-t border-line pt-4">
        <Button size="sm" variant="secondary" disabled={isSelf} loading={busy === "role"} onClick={() => patch({ role: u.role === "admin" ? "user" : "admin" }, "role")}>
          {u.role === "admin" ? "Remove admin role" : "Make admin"}
        </Button>
        <Button size="sm" variant={u.is_active ? "danger" : "secondary"} disabled={isSelf} loading={busy === "active"} onClick={() => patch({ is_active: !u.is_active }, "active")}>
          {u.is_active ? "Suspend account" : "Reactivate account"}
        </Button>
      </div>
      <form onSubmit={adjust} className="space-y-3 border-t border-line pt-4">
        <p className="text-[13px] font-medium">Wallet adjustment</p>
        <div className="grid grid-cols-2 gap-3">
          <Field label="Type">
            <Select value={adj.entry_type} onChange={(e) => setAdj({ ...adj, entry_type: e.target.value })}>
              <option value="credit">Credit</option>
              <option value="debit">Debit</option>
            </Select>
          </Field>
          <Field label="Amount (major units)"><Input required type="number" min="0.01" step="0.01" value={adj.amount} onChange={(e) => setAdj({ ...adj, amount: e.target.value })} /></Field>
        </div>
        <Field label="Reason"><Input required minLength={3} value={adj.description} onChange={(e) => setAdj({ ...adj, description: e.target.value })} /></Field>
        <Button type="submit" size="sm" variant="secondary" loading={busy === "adj"}>Apply adjustment</Button>
      </form>
      <ErrorText>{error}</ErrorText>
    </div>
  );
}

export default function AdminUsersPage() {
  const { user: me } = useAuth();
  const [q, setQ] = useState("");
  const [role, setRole] = useState("");
  const [page, setPage] = useState(1);
  const [selected, setSelected] = useState<AdminUser | null>(null);
  const list = useApi<Page<AdminUser>>(`/api/admin/users${qs({ q, role, page, page_size: 50 })}`);
  const cfg = useApi<PaymentConfig>("/api/payments/config");

  return (
    <Container className="py-8">
      <PageHeader title="Users" description="Registered customers and administrators." />
      <div className="mb-3 grid gap-2 sm:grid-cols-[1fr_180px]">
        <Input placeholder="Name or email" value={q} onChange={(e) => { setQ(e.target.value); setPage(1); }} />
        <Select value={role} onChange={(e) => { setRole(e.target.value); setPage(1); }}>
          <option value="">All roles</option>
          <option value="user">Customers</option>
          <option value="admin">Admins</option>
        </Select>
      </div>
      <Panel padded={false}>
        {list.error && <div className="p-5"><ErrorText>{list.error.message}</ErrorText></div>}
        {list.loading && !list.data ? <Loading /> : list.data?.items.length === 0 ? <EmptyState title="No users found" /> : list.data && (
          <>
            <Table>
              <thead><tr><Th>Name</Th><Th>Email</Th><Th>Role</Th><Th>Status</Th><Th className="text-right">Wallet</Th><Th className="text-right" >Services</Th><Th>Joined</Th><Th /></tr></thead>
              <tbody>
                {list.data.items.map((u) => (
                  <tr key={u.id}>
                    <Td className="font-medium">{u.full_name}</Td>
                    <Td className="text-[13px]">{u.email}</Td>
                    <Td>{u.role === "admin" ? <Badge tone="accent">Admin</Badge> : <span className="text-[13px] text-muted">Customer</span>}</Td>
                    <Td>{u.is_active ? <Badge tone="ok">Active</Badge> : <Badge tone="bad">Suspended</Badge>}</Td>
                    <Td className="text-right tabular whitespace-nowrap">{cfg.data ? money(u.wallet_balance, cfg.data.currency) : "—"}</Td>
                    <Td className="text-right tabular whitespace-nowrap" ><span title="numbers · proxies · RDPs">{u.numbers_count} · {u.proxies_count} · {u.rdps_count}</span></Td>
                    <Td className="text-[13px] whitespace-nowrap text-muted">{date(u.created_at)}</Td>
                    <Td className="text-right"><Button size="sm" variant="secondary" onClick={() => setSelected(u)}>Manage</Button></Td>
                  </tr>
                ))}
              </tbody>
            </Table>
            <Pagination page={page} pageSize={50} total={list.data.total} onPage={setPage} />
          </>
        )}
      </Panel>
      {selected && (
        <Modal title={selected.full_name} onClose={() => setSelected(null)}>
          <ManageUser u={selected} isSelf={selected.id === me?.id} onDone={() => { setSelected(null); list.reload(); }} />
        </Modal>
      )}
    </Container>
  );
}
