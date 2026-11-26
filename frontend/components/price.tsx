import { kes, usd } from "@/lib/format";
import { cx } from "./ui";

/**
 * The one way prices are displayed: USD first, KES underneath in smaller muted text.
 * Values come from the API (services/pricing.py) — components never convert currencies themselves.
 *
 *   $3.85 USD
 *   KES 500.00
 */
export function Price({
  usd: usdMinor,
  kes: kesMinor,
  size = "md",
  align = "left",
  className,
}: {
  usd: number;
  kes: number;
  size?: "sm" | "md" | "lg";
  align?: "left" | "right";
  className?: string;
}) {
  return (
    <div className={cx("tabular leading-tight", align === "right" && "text-right", className)}>
      <p className={cx("whitespace-nowrap font-medium text-ink", size === "sm" && "text-[13px]", size === "md" && "text-[15px]", size === "lg" && "text-xl font-semibold")}>
        {usd(usdMinor)}
      </p>
      <p className={cx("mt-0.5 whitespace-nowrap text-muted", size === "lg" ? "text-[13px]" : "text-xs")}>{kes(kesMinor)}</p>
    </div>
  );
}

/** Short form for tight table cells and notices: "$3.85 USD · KES 500.00". */
export function priceText(usdMinor: number, kesMinor: number): string {
  return `${usd(usdMinor)} · ${kes(kesMinor)}`;
}

/** Admin view of a catalogue price: both currencies plus which one the price is set in. */
export function ListedPrice({ p, align = "right" }: { p: { price_usd: number; price_kes: number; currency: string }; align?: "left" | "right" }) {
  return (
    <div className={align === "right" ? "text-right" : undefined}>
      <Price usd={p.price_usd} kes={p.price_kes} size="sm" align={align} />
      <span className="mt-0.5 block text-[11px] text-muted">Set in {p.currency}</span>
    </div>
  );
}
