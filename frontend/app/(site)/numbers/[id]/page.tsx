"use client";

import Link from "next/link";
import { use } from "react";
import { NumberStatusBadge } from "@/components/status";
import { ButtonLink, Container, Dl, ErrorText, IsoTag, Loading, Notice, Panel } from "@/components/ui";
import { useAuth } from "@/lib/auth";
import { NUMBER_TYPE_LABEL, period, prettyNumber } from "@/lib/format";
import { useApi } from "@/lib/use-api";
import type { PhoneNumber } from "@/lib/types";
import { Price } from "@/components/price";

export default function NumberDetailPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const { user } = useAuth();
  const { data: n, error, loading } = useApi<PhoneNumber>(`/api/numbers/${id}`);

  return (
    <Container className="py-8">
      <Link href="/numbers" className="text-[13px] text-muted hover:text-ink">← All numbers</Link>
      {loading && <Loading />}
      {error && <div className="mt-4"><ErrorText>{error.status === 404 ? "This number is no longer listed." : error.message}</ErrorText></div>}
      {n && (
        <div className="mt-4 grid gap-6 lg:grid-cols-[1fr_340px]">
          <Panel>
            <div className="flex flex-wrap items-center gap-2">
              <IsoTag iso={n.country.iso_code} />
              <span className="text-sm text-muted">{n.country.name}</span>
              <NumberStatusBadge status={n.status} />
            </div>
            <p className="mt-3 font-mono text-2xl font-medium tracking-tight tabular">{prettyNumber(n.number, n.country.dial_code)}</p>
            <div className="mt-6">
              <Dl
                items={[
                  ["Country", `${n.country.name} (${n.country.dial_code})`],
                  ["Type", NUMBER_TYPE_LABEL[n.number_type]],
                  ["Supports", [n.sms_capable && "SMS", n.voice_capable && "Voice calls"].filter(Boolean).join(", ") || "—"],
                  ["Billing period", n.billing_period_days ? `${n.billing_period_days} days` : "No expiry"],
                ]}
              />
            </div>
            <Notice tone="neutral" className="mt-5">
              Supported features become usable once the number is activated and connected to the telecom network. Your order’s progress
              shows exactly where activation stands.
            </Notice>
          </Panel>

          <Panel className="h-fit">
            <p className="text-[13px] text-muted">Price</p>
            <Price usd={n.price_usd} kes={n.price_kes} size="lg" className="mt-1" />
            <p className="mt-1 text-[13px] text-muted">{period(n.billing_period_days)}</p>
            <div className="mt-5">
              {n.status !== "available" ? (
                <Notice tone="warn">This number is reserved by another order. Check back later or choose another number.</Notice>
              ) : user ? (
                <ButtonLink href={`/checkout/number/${n.id}`} className="w-full">
                  Select this number
                </ButtonLink>
              ) : (
                <div className="space-y-2">
                  <ButtonLink href={`/login?next=/checkout/number/${n.id}`} className="w-full">
                    Sign in to continue
                  </ButtonLink>
                  <ButtonLink href={`/register?next=/checkout/number/${n.id}`} variant="secondary" className="w-full">
                    Create an account
                  </ButtonLink>
                </div>
              )}
            </div>
          </Panel>
        </div>
      )}
    </Container>
  );
}
