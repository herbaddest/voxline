"use client";

import Link from "next/link";
import { useState } from "react";
import { Price } from "@/components/price";
import { RequireAuth } from "@/components/require-auth";
import { OrderStatusBadge, PaymentStatusBadge, ProgressSteps, ServiceTypeBadge } from "@/components/status";
import { ButtonLink, Container, EmptyState, ErrorText, IsoTag, Loading, PageHeader, Pagination, Panel, Select, cx } from "@/components/ui";
import { qs } from "@/lib/api";
import { date, relative } from "@/lib/format";
import { useApi } from "@/lib/use-api";
import { labelClass } from "@/lib/services";
import type { Order, Page, ServiceType } from "@/lib/types";

const PAGE_SIZE = 10;

function ProgressList() {
  const [openOnly, setOpenOnly] = useState(false);
  const [type, setType] = useState<ServiceType | "">("");
  const [page, setPage] = useState(1);
  const { data, error, loading } = useApi<Page<Order>>(`/api/progress${qs({ open_only: openOnly || undefined, service_type: type, page, page_size: PAGE_SIZE })}`);

  return (
    <Container className="py-8">
      <PageHeader
        title="Progress"
        description="Track every order (numbers, proxies and RDPs) from payment to delivery."
        action={
          <div className="flex flex-wrap items-center gap-2">
          <div className="w-44">
          <Select value={type} onChange={(e) => { setType(e.target.value as ServiceType | ""); setPage(1); }} aria-label="Category">
            <option value="">All categories</option>
            <option value="number">Numbers</option>
            <option value="proxy">Proxies</option>
            <option value="rdp">RDPs</option>
          </Select>
          </div>
          <div className="inline-flex rounded border border-line-strong bg-panel p-0.5 text-[13px]">
            {[
              ["All orders", false],
              ["In progress", true],
            ].map(([label, val]) => (
              <button
                key={String(label)}
                onClick={() => {
                  setOpenOnly(val as boolean);
                  setPage(1);
                }}
                className={cx("rounded-sm px-3 py-1", openOnly === val ? "bg-subtle font-medium" : "text-muted")}
              >
                {label as string}
              </button>
            ))}
          </div>
          </div>
        }
      />
      {error && <ErrorText>{error.message}</ErrorText>}
      {loading && !data && <Loading />}
      {data && data.items.length === 0 && (
        <Panel padded={false}>
          <EmptyState
            title={openOnly || type ? "No matching orders" : "No orders yet"}
            action={
              <div className="flex flex-wrap justify-center gap-2">
                <ButtonLink href="/numbers" variant="secondary" size="sm">Numbers</ButtonLink>
                <ButtonLink href="/proxies" variant="secondary" size="sm">Proxies</ButtonLink>
                <ButtonLink href="/rdps" variant="secondary" size="sm">RDPs</ButtonLink>
              </div>
            }
          >
            When you order a number, proxy or RDP server, its progress appears here.
          </EmptyState>
        </Panel>
      )}
      {data && data.items.length > 0 && (
        <Panel padded={false}>
          <ul className="divide-y divide-line">
            {data.items.map((o) => (
              <li key={o.reference}>
                <Link href={`/progress/${o.reference}`} className="block px-5 py-4 hover:bg-[#fbfaf8]">
                  <div className="flex flex-wrap items-start justify-between gap-3">
                    <div className="min-w-0">
                      <div className="flex flex-wrap items-center gap-2">
                        <ServiceTypeBadge type={o.service_type} />
                        <span className="font-mono text-[13px] text-muted">{o.reference}</span>
                        <OrderStatusBadge status={o.status} />
                        <PaymentStatusBadge status={o.payment_status} />
                      </div>
                      <div className="mt-1.5 flex items-center gap-2">
                        <IsoTag iso={o.country_iso} />
                        <span className={`font-medium ${labelClass(o.service_type)}`}>{o.item_label}</span>
                        <span className="text-[13px] text-muted">· {o.item_detail ? `${o.item_detail} · ` : ""}{o.country}</span>
                      </div>
                    </div>
                    <div className="text-right text-[13px]">
                      <Price usd={o.price_usd} kes={o.price_kes} size="sm" align="right" />
                      <p className="mt-1 text-xs text-muted">Ordered {date(o.created_at)}</p>
                    </div>
                  </div>
                  <div className="mt-3">
                    <ProgressSteps status={o.status} compact />
                  </div>
                  <p className="mt-2 text-xs text-muted">
                    Updated {relative(o.status_updated_at)}
                    {o.status_note && ` · ${o.status_note}`}
                  </p>
                </Link>
              </li>
            ))}
          </ul>
          <Pagination page={page} pageSize={PAGE_SIZE} total={data.total} onPage={setPage} />
        </Panel>
      )}
    </Container>
  );
}

export default function ProgressPage() {
  return (
    <RequireAuth>
      <ProgressList />
    </RequireAuth>
  );
}
