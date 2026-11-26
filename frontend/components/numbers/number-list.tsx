import Link from "next/link";
import { NUMBER_TYPE_LABEL, period, prettyNumber } from "@/lib/format";
import { Price } from "../price";
import type { PhoneNumber } from "@/lib/types";
import { NumberStatusBadge } from "../status";
import { IsoTag, cx } from "../ui";

function Capabilities({ n }: { n: PhoneNumber }) {
  const caps = [n.sms_capable && "SMS", n.voice_capable && "Voice"].filter(Boolean).join(" · ");
  return <span className="text-xs text-muted">{caps || "—"}</span>;
}

/** Shared list used on the homepage and the Numbers page. Table on desktop, stacked rows on mobile. */
export function NumberList({ numbers }: { numbers: PhoneNumber[] }) {
  return (
    <div>
      <div className="hidden grid-cols-[1.6fr_1.2fr_0.8fr_0.8fr_1fr_auto] items-center gap-4 border-b border-line bg-[#fbfaf8] px-5 py-2.5 text-xs font-medium text-muted md:grid">
        <span>Number</span>
        <span>Country</span>
        <span>Type</span>
        <span>Status</span>
        <span className="text-right">Price</span>
        <span className="w-16" />
      </div>
      <ul className="divide-y divide-line">
        {numbers.map((n) => {
          const selectable = n.status === "available";
          return (
            <li key={n.id}>
              <Link
                href={`/numbers/${n.id}`}
                className={cx(
                  "grid grid-cols-[1fr_auto] items-center gap-x-4 gap-y-1 px-5 py-3.5 transition-colors hover:bg-[#fbfaf8] md:grid-cols-[1.6fr_1.2fr_0.8fr_0.8fr_1fr_auto]",
                  !selectable && "opacity-70",
                )}
              >
                <span className="font-mono text-[14px] font-medium tabular">{prettyNumber(n.number, n.country.dial_code)}</span>
                <span className="row-span-2 self-start md:hidden"><Price usd={n.price_usd} kes={n.price_kes} size="sm" align="right" /></span>
                <span className="flex items-center gap-2 text-sm">
                  <IsoTag iso={n.country.iso_code} />
                  <span className="truncate">{n.country.name}</span>
                </span>
                <span className="flex items-center justify-end gap-2 md:hidden">
                  <NumberStatusBadge status={n.status} />
                </span>
                <span className="hidden flex-col md:flex">
                  <span className="text-sm">{NUMBER_TYPE_LABEL[n.number_type]}</span>
                  <Capabilities n={n} />
                </span>
                <span className="hidden md:block">
                  <NumberStatusBadge status={n.status} />
                </span>
                <span className="hidden text-right md:block">
                  <Price usd={n.price_usd} kes={n.price_kes} size="sm" align="right" />
                  <span className="mt-0.5 block text-[11px] text-muted">{period(n.billing_period_days)}</span>
                </span>
                <span className="hidden w-16 text-right text-[13px] font-medium text-accent md:block">{selectable ? "Select →" : "View"}</span>
              </Link>
            </li>
          );
        })}
      </ul>
    </div>
  );
}
