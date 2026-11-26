"use client";

import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useMemo, useState } from "react";
import { NumberList } from "@/components/numbers/number-list";
import { Button, Container, EmptyState, ErrorText, Input, Loading, PageHeader, Pagination, Panel, Select, cx } from "@/components/ui";
import { qs } from "@/lib/api";
import { useApi } from "@/lib/use-api";
import type { Country, Page, PhoneNumber } from "@/lib/types";

const PAGE_SIZE = 20;

function NumbersBrowser() {
  const router = useRouter();
  const params = useSearchParams();
  const country = params.get("country") || "";
  const type = params.get("type") || "";
  const sort = params.get("sort") || "price_asc";
  const availableOnly = params.get("available") === "1";
  const page = Number(params.get("page") || 1);
  const [countrySearch, setCountrySearch] = useState("");
  const [numberSearch, setNumberSearch] = useState(params.get("q") || "");
  const q = params.get("q") || "";

  const countries = useApi<Country[]>("/api/countries");
  const list = useApi<Page<PhoneNumber>>(
    `/api/numbers${qs({ country, q, number_type: type, sort, available_only: availableOnly || undefined, page, page_size: PAGE_SIZE })}`,
  );

  function update(next: Record<string, string | undefined>) {
    const s = new URLSearchParams(params.toString());
    for (const [k, v] of Object.entries(next)) {
      if (v) s.set(k, v);
      else s.delete(k);
    }
    if (!("page" in next)) s.delete("page");
    router.replace(`/numbers${s.toString() ? `?${s}` : ""}`, { scroll: false });
  }

  useEffect(() => {
    const t = setTimeout(() => {
      if (numberSearch !== q) update({ q: numberSearch || undefined });
    }, 300);
    return () => clearTimeout(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [numberSearch]);

  const visibleCountries = useMemo(() => {
    const all = countries.data || [];
    const term = countrySearch.trim().toLowerCase();
    return term ? all.filter((c) => c.name.toLowerCase().includes(term) || c.iso_code.toLowerCase() === term || c.dial_code.includes(term)) : all;
  }, [countries.data, countrySearch]);

  const selected = countries.data?.find((c) => c.iso_code === country);

  return (
    <Container className="py-8">
      <PageHeader title="Numbers" description="Browse virtual numbers by country. Prices include the first billing period." />

      <div className="grid gap-6 lg:grid-cols-[240px_1fr]">
        <aside>
          <Select className="lg:hidden" value={country} onChange={(e) => update({ country: e.target.value || undefined })} aria-label="Country">
            <option value="">All countries</option>
            {countries.data?.map((c) => (
              <option key={c.id} value={c.iso_code}>{c.name} ({c.available_count})</option>
            ))}
          </Select>
          <Panel padded={false} className="hidden lg:block">
            <div className="border-b border-line p-3">
              <Input placeholder="Search countries" value={countrySearch} onChange={(e) => setCountrySearch(e.target.value)} aria-label="Search countries" />
            </div>
            <ul className="max-h-[22rem] overflow-y-auto py-1 lg:max-h-[32rem]">
              <li>
                <button
                  onClick={() => update({ country: undefined })}
                  className={cx("flex w-full items-center justify-between px-3 py-2 text-left text-sm hover:bg-subtle", !country && "bg-subtle font-medium")}
                >
                  All countries
                </button>
              </li>
              {visibleCountries.map((c) => (
                <li key={c.id}>
                  <button
                    onClick={() => update({ country: c.iso_code })}
                    className={cx(
                      "flex w-full items-center justify-between gap-2 px-3 py-2 text-left text-sm hover:bg-subtle",
                      country === c.iso_code && "bg-subtle font-medium",
                    )}
                  >
                    <span className="truncate">{c.name}</span>
                    <span className="text-xs text-muted tabular">{c.available_count}</span>
                  </button>
                </li>
              ))}
              {countries.data && visibleCountries.length === 0 && <li className="px-3 py-2 text-[13px] text-muted">No matching country.</li>}
            </ul>
          </Panel>
        </aside>

        <section className="min-w-0">
          <div className="mb-3 grid gap-2 sm:grid-cols-[1fr_auto_auto_auto]">
            <Input placeholder="Search by digits, e.g. 711" value={numberSearch} onChange={(e) => setNumberSearch(e.target.value)} aria-label="Search numbers" />
            <Select value={type} onChange={(e) => update({ type: e.target.value || undefined })} aria-label="Number type" className="sm:w-36">
              <option value="">All types</option>
              <option value="mobile">Mobile</option>
              <option value="local">Local</option>
              <option value="toll_free">Toll-free</option>
            </Select>
            <Select value={sort} onChange={(e) => update({ sort: e.target.value })} aria-label="Sort" className="sm:w-44">
              <option value="price_asc">Price: low to high</option>
              <option value="price_desc">Price: high to low</option>
              <option value="newest">Newest first</option>
              <option value="number">Number</option>
            </Select>
            <label className="flex h-9 items-center gap-2 rounded border border-line-strong bg-panel px-3 text-[13px]">
              <input type="checkbox" checked={availableOnly} onChange={(e) => update({ available: e.target.checked ? "1" : undefined })} className="accent-[#777b63]" />
              Available only
            </label>
          </div>

          <Panel padded={false}>
            <div className="flex items-center justify-between border-b border-line px-5 py-3 text-[13px] text-muted">
              <span>
                {list.data ? `${list.data.total} number${list.data.total === 1 ? "" : "s"}` : "\u00a0"}
                {selected && ` in ${selected.name}`}
              </span>
              {(country || q || type || availableOnly) && (
                <Button
                  size="sm"
                  variant="ghost"
                  onClick={() => {
                    setNumberSearch("");
                    router.replace("/numbers");
                  }}
                >
                  Clear filters
                </Button>
              )}
            </div>
            {list.error ? (
              <div className="p-5">
                <ErrorText>{list.error.message}</ErrorText>
              </div>
            ) : list.loading && !list.data ? (
              <Loading />
            ) : list.data && list.data.items.length === 0 ? (
              <EmptyState title="No numbers match these filters">Try another country or clear the search.</EmptyState>
            ) : list.data ? (
              <>
                <NumberList numbers={list.data.items} />
                <Pagination page={page} pageSize={PAGE_SIZE} total={list.data.total} onPage={(p) => update({ page: String(p) })} />
              </>
            ) : null}
          </Panel>
          <p className="mt-3 text-xs text-muted">
            Reserved numbers are held by another customer’s unpaid order and may become available again.
          </p>
        </section>
      </div>
    </Container>
  );
}

export default function NumbersPage() {
  return (
    <Suspense fallback={<Loading />}>
      <NumbersBrowser />
    </Suspense>
  );
}
