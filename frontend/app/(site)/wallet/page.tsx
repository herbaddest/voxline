"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";
import { RequireAuth } from "@/components/require-auth";
import { TxStatusBadge } from "@/components/status";
import { MpesaPay } from "@/components/payments/mpesa-pay";
import { Button, ButtonLink, Container, EmptyState, ErrorText, Loading, Notice, PageHeader, Pagination, Panel, PanelHeader, Table, Td, Th, cx } from "@/components/ui";
import { api, qs } from "@/lib/api";
import { amount, credits, dateTime, gatewayLabel, kes, kesExact, rateLabel } from "@/lib/format";
import { useApi } from "@/lib/use-api";
import type { CreditPack, Page, Transaction, Wallet, WalletEntry } from "@/lib/types";

const KIND_LABEL: Record<WalletEntry["kind"], string> = { deposit: "Credits bought", order_payment: "Order", refund: "Refund", adjustment: "Adjustment" };

function TopUp({ onPaid }: { onPaid: () => void }) {
  const params = useSearchParams();
  const packs = useApi<CreditPack[]>("/api/wallet/packs");
  const need = Number(params.get("need") || 0) || 0;
  const ret = params.get("return");
  const returnTo = ret && ret.startsWith("/") && !ret.startsWith("//") ? ret : null;
  const [picked, setPicked] = useState<number | null>(null);
  const [paid, setPaid] = useState<Transaction | null>(null);

  const list = packs.data ?? [];
  const suggested = list.find((p) => p.credits >= need) ?? list[list.length - 1];
  const chosen = list.find((p) => p.id === picked) ?? (need ? suggested : undefined);

  if (packs.loading && !packs.data) return <Loading />;
  if (packs.error) return <ErrorText>{packs.error.message}</ErrorText>;
  if (list.length === 0) return <p className="text-sm text-muted">No credit packs are on sale right now.</p>;

  if (paid) {
    return (
      <div className="space-y-3">
        <Notice tone="ok" title="Credits added">
          {paid.amount_usd ? credits(paid.amount_usd) : kesExact(paid.amount)} in credits was added to your balance. M-Pesa confirmed {kesExact(paid.amount_paid ?? paid.amount)}
          {paid.mpesa_receipt ? ` (receipt ${paid.mpesa_receipt})` : ""}.
        </Notice>
        {returnTo ? <ButtonLink href={returnTo} className="w-full">Continue your order</ButtonLink> : null}
        <Button variant="secondary" className="w-full" onClick={() => setPaid(null)}>Buy more credits</Button>
      </div>
    );
  }

  return (
    <div className="space-y-3">
      {need > 0 && <Notice tone="neutral">Your order needs {credits(need)} more in credits.</Notice>}
      <div role="radiogroup" aria-label="Credit pack" className="grid grid-cols-2 gap-2">
        {list.map((p) => {
          const on = chosen?.id === p.id;
          return (
            <button
              key={p.id}
              type="button"
              role="radio"
              aria-checked={on}
              onClick={() => setPicked(p.id)}
              className={cx("rounded border px-3 py-2.5 text-left transition-colors", on ? "border-accent bg-accent-soft" : "border-line-strong bg-panel hover:bg-subtle")}
            >
              <span className="block text-base font-semibold tabular">{credits(p.credits)}</span>
              <span className="block text-xs text-muted tabular">{kesExact(p.total)}</span>
              {p.label && <span className="mt-1 block text-[11px] font-medium text-accent-dark">{p.label}</span>}
            </button>
          );
        })}
      </div>
      {chosen && (
        <div className="space-y-1 rounded border border-line bg-[#fbfaf8] px-3 py-2.5 text-[13px]">
          <div className="flex justify-between"><span className="text-muted">Credits</span><span className="tabular">{credits(chosen.credits)}</span></div>
          <div className="flex justify-between"><span className="text-muted">KES equivalent</span><span className="tabular">{kes(chosen.price_kes)}</span></div>
          {chosen.fee_amount > 0 && <div className="flex justify-between"><span className="text-muted">Fee</span><span className="tabular">{kes(chosen.fee_amount)}</span></div>}
          {chosen.rounding > 0 && <div className="flex justify-between"><span className="text-muted">Rounded to whole shillings</span><span className="tabular">{kes(chosen.rounding)}</span></div>}
          <div className="flex justify-between border-t border-line pt-1 font-medium"><span>You pay by M-Pesa</span><span className="tabular">{kesExact(chosen.total)}</span></div>
          <p className="text-[11px] text-muted">{rateLabel(chosen.fx_rate)}</p>
        </div>
      )}
      {chosen ? (
        <MpesaPay
          key={chosen.id}
          amount={chosen.total}
          label={`Buy ${credits(chosen.credits)} for ${kesExact(chosen.total)}`}
          start={(phone) => api<Transaction>("/api/payments/palpluss/stk/topup", { method: "POST", body: { pack_id: chosen.id, phone } })}
          onSuccess={(t) => { setPaid(t); onPaid(); }}
          note="Credits are added as soon as M-Pesa confirms the payment to our server — never before."
        />
      ) : (
        <Button className="w-full" disabled>Choose a pack</Button>
      )}
    </div>
  );
}

function WalletView() {
  const wallet = useApi<Wallet>("/api/wallet");
  const [tab, setTab] = useState<"ledger" | "payments">("ledger");
  const [page, setPage] = useState(1);
  const ledger = useApi<Page<WalletEntry>>(tab === "ledger" ? `/api/wallet/ledger${qs({ page, page_size: 15 })}` : null);
  const txs = useApi<Page<Transaction>>(tab === "payments" ? `/api/wallet/transactions${qs({ page, page_size: 15 })}` : null);

  return (
    <Container className="py-8">
      <PageHeader title="Credits" description="Buy credits once, then use them for numbers, proxies and RDPs. 1 credit = $1." />
      <div className="grid gap-6 lg:grid-cols-[1fr_320px]">
        <div className="min-w-0 space-y-6 lg:order-1">
          <Panel>
            <p className="text-[13px] text-muted">Your credits</p>
            <p className="mt-1 text-2xl font-semibold tabular">{wallet.data ? credits(wallet.data.balance) : "—"}</p>
            {wallet.data && (
              <p className="mt-1 text-xs text-muted">
                ≈ {kes(wallet.data.balance_kes)} at today’s rate · Updated {dateTime(wallet.data.updated_at)}
              </p>
            )}
          </Panel>

          <Panel padded={false}>
            <div className="flex gap-4 border-b border-line px-5">
              {(["ledger", "payments"] as const).map((t) => (
                <button key={t} onClick={() => { setTab(t); setPage(1); }} className={cx("-mb-px border-b-2 py-3 text-[13px]", tab === t ? "border-accent font-medium" : "border-transparent text-muted hover:text-ink")}>
                  {t === "ledger" ? "Credit history" : "Top-ups"}
                </button>
              ))}
            </div>

            {tab === "ledger" && (
              ledger.loading && !ledger.data ? <Loading /> : ledger.error ? <div className="p-5"><ErrorText>{ledger.error.message}</ErrorText></div> :
              ledger.data && ledger.data.items.length === 0 ? <EmptyState title="No activity yet">Top-ups, orders and refunds will be listed here.</EmptyState> :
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
                            {e.entry_type === "credit" ? "+" : "−"}{amount(e.amount, e.currency)}
                          </Td>
                          <Td className="text-right text-muted tabular whitespace-nowrap">{amount(e.balance_after, e.currency)}</Td>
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
              txs.data && txs.data.items.length === 0 ? <EmptyState title="No top-ups yet" /> :
              txs.data && (
                <>
                  <Table>
                    <thead><tr><Th>Date</Th><Th>Reference</Th><Th>Status</Th><Th>Paid with</Th><Th className="text-right">Credits</Th><Th className="text-right">Paid</Th><Th /></tr></thead>
                    <tbody>
                      {txs.data.items.map((t) => (
                        <tr key={t.reference}>
                          <Td className="whitespace-nowrap text-muted">{dateTime(t.created_at)}</Td>
                          <Td className="font-mono text-xs">{t.reference}{t.order_reference && <span className="block font-sans text-muted">Order {t.order_reference}</span>}</Td>
                          <Td><TxStatusBadge status={t.status} />{t.gateway_response && t.status !== "success" && <span className="mt-0.5 block text-xs text-muted">{t.gateway_response}</span>}</Td>
                          <Td className="text-muted">
                            {gatewayLabel(t.gateway)}
                            {t.phone_masked && <span className="block text-xs tabular">{t.phone_masked}</span>}
                            {t.mpesa_receipt && <span className="block font-mono text-xs">{t.mpesa_receipt}</span>}
                          </Td>
                          <Td className="text-right font-medium tabular whitespace-nowrap">{t.amount_usd ? credits(t.amount_usd) : "—"}</Td>
                          <Td className="text-right text-muted tabular whitespace-nowrap">{amount(t.amount, t.currency)}</Td>
                          <Td className="text-right">{t.status === "pending" && <Link href={`/wallet/payment?reference=${t.reference}`} className="text-[13px] text-accent">Check status</Link>}</Td>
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
          <PanelHeader title="Top up" description="Choose a pack and pay the exact KES amount shown by M-Pesa." />
          <div className="p-5"><TopUp onPaid={() => { wallet.reload(); ledger.reload(); txs.reload(); }} /></div>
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
