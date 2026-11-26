"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";
import { RequireAuth } from "@/components/require-auth";
import { TxStatusBadge } from "@/components/status";
import { Button, Container, EmptyState, ErrorText, Field, Input, Loading, Notice, PageHeader, Pagination, Panel, PanelHeader, Table, Td, Th, cx } from "@/components/ui";
import { api, ApiError, qs } from "@/lib/api";
import { dateTime, money, usd } from "@/lib/format";
import { useApi } from "@/lib/use-api";
import type { Page, PaymentConfig, Transaction, Wallet, WalletEntry } from "@/lib/types";

const KIND_LABEL: Record<WalletEntry["kind"], string> = { deposit: "Deposit", order_payment: "Order payment", refund: "Refund", adjustment: "Adjustment" };

function DepositForm({ config }: { config: PaymentConfig }) {
  const params = useSearchParams();
  const suggested = Math.max(config.min_deposit, Number(params.get("amount") || 0) || 0);
  const [amount, setAmount] = useState(suggested ? String(suggested) : "");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const ret = params.get("return");

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    setBusy(true);
    try {
      if (ret && ret.startsWith("/") && !ret.startsWith("//")) sessionStorage.setItem("voxline_return", ret);
      const res = await api<{ authorization_url: string }>("/api/payments/paystack/initialize", { method: "POST", body: { amount: Number(amount) } });
      window.location.href = res.authorization_url; // Paystack hosted checkout
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not start payment");
      setBusy(false);
    }
  }

  if (!config.configured) {
    return (
      <Notice tone="warn" title="Deposits are not enabled yet">
        Paystack has not been configured on this server, so no payment can be taken. Once an administrator adds the Paystack keys, you’ll be
        able to top up here. Your balance is unaffected.
      </Notice>
    );
  }

  return (
    <form onSubmit={submit} className="space-y-3">
      <Field label={`Amount (${config.currency})`} hint={`Between ${config.min_deposit.toLocaleString()} and ${config.max_deposit.toLocaleString()} ${config.currency}.`}>
        <Input type="number" inputMode="numeric" min={config.min_deposit} max={config.max_deposit} step={1} required value={amount} onChange={(e) => setAmount(e.target.value)} />
      </Field>
      <div className="flex flex-wrap gap-1.5">
        {[500, 1000, 2500, 5000].filter((v) => v >= config.min_deposit && v <= config.max_deposit).map((v) => (
          <button type="button" key={v} onClick={() => setAmount(String(v))} className={cx("rounded border px-2.5 py-1 text-xs", amount === String(v) ? "border-accent bg-accent-soft" : "border-line-strong bg-panel hover:bg-subtle")}>
            {v.toLocaleString()}
          </button>
        ))}
      </div>
      <ErrorText>{error}</ErrorText>
      <Button type="submit" className="w-full" loading={busy}>Continue to Paystack</Button>
      <p className="text-xs text-muted">You’ll complete payment on Paystack’s secure page. Funds are added after Paystack confirms the payment to our server.</p>
    </form>
  );
}

function WalletView() {
  const wallet = useApi<Wallet>("/api/wallet");
  const config = useApi<PaymentConfig>("/api/payments/config");
  const [tab, setTab] = useState<"ledger" | "payments">("ledger");
  const [page, setPage] = useState(1);
  const ledger = useApi<Page<WalletEntry>>(tab === "ledger" ? `/api/wallet/ledger${qs({ page, page_size: 15 })}` : null);
  const txs = useApi<Page<Transaction>>(tab === "payments" ? `/api/wallet/transactions${qs({ page, page_size: 15 })}` : null);

  return (
    <Container className="py-8">
      <PageHeader title="Wallet" description="Prepaid balance in Kenyan Shillings, used to pay for numbers, proxies and RDPs." />
      <div className="grid gap-6 lg:grid-cols-[1fr_320px]">
        <div className="min-w-0 space-y-6 lg:order-1">
          <Panel>
            <p className="text-[13px] text-muted">Current balance</p>
            <p className="mt-1 text-2xl font-semibold tabular">{wallet.data ? money(wallet.data.balance, wallet.data.currency) : "—"}</p>
            {wallet.data && (
              <p className="mt-1 text-xs text-muted">
                ≈ {usd(wallet.data.balance_usd)} at today’s rate · Updated {dateTime(wallet.data.updated_at)}
              </p>
            )}
          </Panel>

          <Panel padded={false}>
            <div className="flex gap-4 border-b border-line px-5">
              {(["ledger", "payments"] as const).map((t) => (
                <button key={t} onClick={() => { setTab(t); setPage(1); }} className={cx("-mb-px border-b-2 py-3 text-[13px]", tab === t ? "border-accent font-medium" : "border-transparent text-muted hover:text-ink")}>
                  {t === "ledger" ? "Transaction history" : "Deposits & payment status"}
                </button>
              ))}
            </div>

            {tab === "ledger" && (
              ledger.loading && !ledger.data ? <Loading /> : ledger.error ? <div className="p-5"><ErrorText>{ledger.error.message}</ErrorText></div> :
              ledger.data && ledger.data.items.length === 0 ? <EmptyState title="No transactions yet">Deposits, order payments and refunds will be listed here.</EmptyState> :
              ledger.data && (
                <>
                  <Table>
                    <thead><tr><Th>Date</Th><Th>Description</Th><Th>Reference</Th><Th className="text-right">Amount</Th><Th className="text-right">Balance</Th></tr></thead>
                    <tbody>
                      {ledger.data.items.map((e) => (
                        <tr key={e.id}>
                          <Td className="whitespace-nowrap text-muted">{dateTime(e.created_at)}</Td>
                          <Td><span className="block">{KIND_LABEL[e.kind]}</span><span className="block text-xs text-muted">{e.description}</span></Td>
                          <Td className="font-mono text-xs whitespace-nowrap text-muted">{e.reference}</Td>
                          <Td className={cx("text-right font-medium tabular whitespace-nowrap", e.entry_type === "credit" ? "text-ok" : "text-ink")}>
                            {e.entry_type === "credit" ? "+" : "−"}{money(e.amount, e.currency)}
                          </Td>
                          <Td className="text-right text-muted tabular whitespace-nowrap">{money(e.balance_after, e.currency)}</Td>
                        </tr>
                      ))}
                    </tbody>
                  </Table>
                  <Pagination page={page} pageSize={15} total={ledger.data.total} onPage={setPage} />
                </>
              )
            )}

            {tab === "payments" && (
              txs.loading && !txs.data ? <Loading /> : txs.error ? <div className="p-5"><ErrorText>{txs.error.message}</ErrorText></div> :
              txs.data && txs.data.items.length === 0 ? <EmptyState title="No deposits yet" /> :
              txs.data && (
                <>
                  <Table>
                    <thead><tr><Th>Date</Th><Th>Reference</Th><Th>Status</Th><Th>Channel</Th><Th className="text-right">Amount</Th><Th /></tr></thead>
                    <tbody>
                      {txs.data.items.map((t) => (
                        <tr key={t.reference}>
                          <Td className="whitespace-nowrap text-muted">{dateTime(t.created_at)}</Td>
                          <Td className="font-mono text-xs">{t.reference}</Td>
                          <Td><TxStatusBadge status={t.status} />{t.gateway_response && t.status !== "success" && <span className="mt-0.5 block text-xs text-muted">{t.gateway_response}</span>}</Td>
                          <Td className="text-muted">{t.channel || "—"}</Td>
                          <Td className="text-right font-medium tabular whitespace-nowrap">{money(t.amount, t.currency)}</Td>
                          <Td className="text-right">{t.status === "pending" && <Link href={`/wallet/callback?reference=${t.reference}`} className="text-[13px] text-accent">Check status</Link>}</Td>
                        </tr>
                      ))}
                    </tbody>
                  </Table>
                  <Pagination page={page} pageSize={15} total={txs.data.total} onPage={setPage} />
                </>
              )
            )}
          </Panel>
        </div>

        <Panel padded={false} className="h-fit lg:order-2">
          <PanelHeader title="Add funds" description="Card, mobile money and bank via Paystack." />
          <div className="p-5">{config.data ? <DepositForm config={config.data} /> : config.error ? <ErrorText>{config.error.message}</ErrorText> : <Loading />}</div>
        </Panel>
      </div>
    </Container>
  );
}

export default function WalletPage() {
  return (
    <RequireAuth>
      <Suspense fallback={<Loading />}>
        <WalletView />
      </Suspense>
    </RequireAuth>
  );
}
