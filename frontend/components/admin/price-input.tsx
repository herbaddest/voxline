"use client";

import { Input, Select } from "@/components/ui";
import type { PriceCurrency } from "@/lib/types";

/** Amount + pricing currency. The customer always pays in KES; USD prices are converted at the rate set in Admin → Pricing. */
export function PriceInput({
  amount, currency, onAmount, onCurrency,
}: { amount: string; currency: PriceCurrency; onAmount: (v: string) => void; onCurrency: (v: PriceCurrency) => void }) {
  return (
    <div className="flex gap-2">
      <Select aria-label="Pricing currency" value={currency} onChange={(e) => onCurrency(e.target.value as PriceCurrency)} className="!w-[84px] shrink-0">
        <option value="USD">USD</option>
        <option value="KES">KES</option>
      </Select>
      <Input required type="number" min="0.01" step="0.01" value={amount} onChange={(e) => onAmount(e.target.value)} />
    </div>
  );
}
