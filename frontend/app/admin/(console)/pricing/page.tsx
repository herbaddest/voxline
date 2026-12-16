"use client";

import { useEffect, useState } from "react";
import { Button, Container, Dl, EmptyState, ErrorText, Field, Input, Loading, Notice, PageHeader, Pagination, Panel, PanelHeader, Table, Td, Th } from "@/components/ui";
import { api, ApiError, qs } from "@/lib/api";
import { dateTime, kes, rateLabel, usd } from "@/lib/format";
import { useApi } from "@/lib/use-api";
import { CreditPacks } from "@/components/admin/credit-packs";
import type { Page, Pricing, PricingRate } from "@/lib/types";

/** Live example of what a typical price becomes with the values in the form (display only; the backend does the real maths). */
function preview(rate: number, feePercent: number, feeFixedMajor: number, usdMinor: number) {
  const kesMinor = Math.round(usdMinor * rate);
  const fee = Math.round((kesMinor * feePercent) / 100) + Math.round(feeFixedMajor * 100);
  return { kesMinor, fee, total: Math.ceil((kesMinor + fee) / 100) * 100 }; // M-Pesa: whole shillings, rounded up
}

export default function AdminPricingPage() {
  const current = useApi<Pricing>("/api/pricing");
  const [page, setPage] = useState(1);
  const history = useApi<Page<PricingRate>>(`/api/admin/pricing/history${qs({ page, page_size: 15 })}`);
  const [rate, setRate] = useState("");
  const [feePercent, setFeePercent] = useState("0");
  const [feeFixed, setFeeFixed] = useState("0");
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [saved, setSaved] = useState(false);
  const [version, setVersion] = useState(0);

  useEffect(() => {
    if (current.data) {
      setRate(String(current.data.usd_kes_rate));
      setFeePercent(String(current.data.fee_percent));
      setFeeFixed(String(current.data.fee_fixed / 100));
    }
  }, [current.data]);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError("");
    setSaved(false);
    try {
      const out = await api<Pricing>("/api/admin/pricing", {
        method: "POST",
        body: { usd_kes_rate: rate, fee_percent: feePercent || "0", fee_fixed: Math.round(Number(feeFixed || 0) * 100), note: note || null },
      });
      current.setData(out);
      setNote("");
      setSaved(true);
      setVersion((v) => v + 1);
      history.reload();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not save the rate");
    } finally {
      setBusy(false);
    }
  }

  if (current.loading) return <Loading />;
  const c = current.data;
  const ex = preview(Number(rate) || 0, Number(feePercent) || 0, Number(feeFixed) || 0, 1000);

  return (
    <Container className="py-8">
      <PageHeader title="Pricing" description="The USD/KES rate, the top-up fee and the credit packs customers can buy." />
      {current.error && <ErrorText>{current.error.message}</ErrorText>}
      {c?.source === "config" && (
        <Notice tone="warn" className="mb-6">
          No rate has been saved yet. The site is using the starting rate from <code>USD_KES_RATE</code> ({rateLabel(c.usd_kes_rate)}). Save a rate below to manage it here.
        </Notice>
      )}

      <div className="grid gap-6 lg:grid-cols-[1fr_360px]">
        <Panel>
          <PanelHeader title="Update rate" />
          <form onSubmit={submit} className="space-y-4 p-5">
            <div className="grid gap-4 sm:grid-cols-3">
              <Field label="KES per 1 USD">
                <Input required type="number" min="0.0001" step="0.0001" value={rate} onChange={(e) => setRate(e.target.value)} />
              </Field>
              <Field label="Top-up fee (%)" hint="On credit purchases; 0 for none">
                <Input type="number" min="0" max="50" step="0.01" value={feePercent} onChange={(e) => setFeePercent(e.target.value)} />
              </Field>
              <Field label="Fixed fee (KES)" hint="Per top-up, 0 for none">
                <Input type="number" min="0" step="0.01" value={feeFixed} onChange={(e) => setFeeFixed(e.target.value)} />
              </Field>
            </div>
            <Field label="Note (optional)" hint="For example the source of the rate">
              <Input maxLength={255} value={note} onChange={(e) => setNote(e.target.value)} placeholder="CBK indicative rate, 26 Nov" />
            </Field>
            <div className="rounded border border-line bg-[#fbfaf8] px-4 py-3 text-[13px]">
              <p className="text-muted">Example with these values: a {usd(1000)} credit pack</p>
              <p className="mt-1 tabular">
                {ex.fee > 0 ? <>{kes(ex.kesMinor)} + {kes(ex.fee)} fee = </> : null}<span className="font-medium">{kes(ex.total)} charged by M-Pesa</span>
              </p>
            </div>
            <p className="text-xs leading-relaxed text-muted">
              Orders cost credits (1 credit = $1). The rate and fee set what customers pay by M-Pesa in KES — for a credit pack, or for one order paid
              directly — rounded up to whole shillings. Each payment keeps the rate and fee it used. KES-priced items are converted to credits at the current rate.
            </p>
            <div className="flex items-center gap-3">
              <Button type="submit" loading={busy}>Save rate</Button>
              {saved && <span className="text-[13px] text-ok">Saved. New orders use this rate.</span>}
            </div>
            <ErrorText>{error}</ErrorText>
          </form>
        </Panel>

        <Panel className="h-fit">
          <PanelHeader title="Current" />
          <div className="p-5">
            {c && (
              <Dl
                items={[
                  ["Exchange rate", <span key="r" className="font-medium tabular">{rateLabel(c.usd_kes_rate)}</span>],
                  ["Top-up fee", c.fee_percent || c.fee_fixed ? [c.fee_percent ? `${c.fee_percent}%` : "", c.fee_fixed ? kes(c.fee_fixed) : ""].filter(Boolean).join(" + ") : "None"],
                  ["Charged in", c.quote],
                  ["Last changed", c.updated_at ? dateTime(c.updated_at) : "Never (default)"],
                ]}
              />
            )}
          </div>
        </Panel>
      </div>

      <CreditPacks version={version} />

      <Panel className="mt-6">
        <PanelHeader title="History" />
        {history.error ? (
          <div className="p-5"><ErrorText>{history.error.message}</ErrorText></div>
        ) : !history.data ? (
          <Loading />
        ) : history.data.items.length === 0 ? (
          <EmptyState title="No changes yet">Saved rates appear here with who changed them and when.</EmptyState>
        ) : (
          <>
            <Table>
              <thead><tr><Th>Date</Th><Th className="text-right">Rate</Th><Th className="text-right">Fee</Th><Th>Changed by</Th><Th>Note</Th></tr></thead>
              <tbody>
                {history.data.items.map((r, i) => (
                  <tr key={r.id}>
                    <Td className="whitespace-nowrap text-[13px]">{dateTime(r.created_at)}{page === 1 && i === 0 && <span className="ml-2 text-xs text-accent">current</span>}</Td>
                    <Td className="text-right tabular whitespace-nowrap">{r.usd_kes_rate.toFixed(2)}</Td>
                    <Td className="text-right tabular whitespace-nowrap text-[13px]">
                      {r.fee_percent || r.fee_fixed ? [r.fee_percent ? `${r.fee_percent}%` : "", r.fee_fixed ? kes(r.fee_fixed) : ""].filter(Boolean).join(" + ") : "—"}
                    </Td>
                    <Td className="text-[13px]">{r.created_by_email || (r.source === "config" ? "Initial setup" : "—")}</Td>
                    <Td className="text-[13px] text-muted">{r.note || "—"}</Td>
                  </tr>
                ))}
              </tbody>
            </Table>
            <Pagination page={page} total={history.data.total} pageSize={15} onPage={setPage} />
          </>
        )}
      </Panel>
    </Container>
  );
}
