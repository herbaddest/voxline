"use client";

import { useRouter, useSearchParams } from "next/navigation";
import { useMemo, useState, type ReactNode } from "react";
import { Button, EmptyState, ErrorText, Input, Loading, Pagination, Panel, Select, cx } from "@/components/ui";
import type { ApiError } from "@/lib/api";
import type { Country } from "@/lib/types";

/** URL-backed filter state shared by the Proxies and RDPs catalogues. */
export function useFilters(basePath: string) {
  const router = useRouter();
  const params = useSearchParams();
  const get = (k: string) => params.get(k) || "";
  function update(next: Record<string, string | undefined>) {
    const s = new URLSearchParams(params.toString());
    for (const [k, v] of Object.entries(next)) {
      if (v) s.set(k, v);
      else s.delete(k);
    }
    if (!("page" in next)) s.delete("page");
    router.replace(`${basePath}${s.toString() ? `?${s}` : ""}`, { scroll: false });
  }
  const clear = () => router.replace(basePath, { scroll: false });
  const active = [...params.keys()].some((k) => k !== "page" && k !== "sort");
  return { get, update, clear, active, page: Number(params.get("page") || 1) };
}

export function CountryFilter({ countries, value, onChange, unit }: { countries: Country[] | null; value: string; onChange: (iso: string | undefined) => void; unit: string }) {
  const [search, setSearch] = useState("");
  const visible = useMemo(() => {
    const term = search.trim().toLowerCase();
    const all = countries || [];
    return term ? all.filter((c) => c.name.toLowerCase().includes(term) || c.iso_code.toLowerCase() === term) : all;
  }, [countries, search]);

  return (
    <aside>
      <Select className="lg:hidden" value={value} onChange={(e) => onChange(e.target.value || undefined)} aria-label="Country">
        <option value="">All countries</option>
        {countries?.map((c) => (
          <option key={c.id} value={c.iso_code}>{c.name} ({c.available_count})</option>
        ))}
      </Select>
      <Panel padded={false} className="hidden lg:block">
        <div className="border-b border-line p-3">
          <Input placeholder="Search countries" value={search} onChange={(e) => setSearch(e.target.value)} aria-label="Search countries" />
        </div>
        <ul className="max-h-[32rem] overflow-y-auto py-1">
          <li>
            <button onClick={() => onChange(undefined)} className={cx("flex w-full px-3 py-2 text-left text-sm hover:bg-subtle", !value && "bg-subtle font-medium")}>
              All countries
            </button>
          </li>
          {visible.map((c) => (
            <li key={c.id}>
              <button
                onClick={() => onChange(c.iso_code)}
                className={cx("flex w-full items-center justify-between gap-2 px-3 py-2 text-left text-sm hover:bg-subtle", value === c.iso_code && "bg-subtle font-medium")}
              >
                <span className="truncate">{c.name}</span>
                <span className="text-xs text-muted tabular" title={`${c.available_count} ${unit} in stock`}>{c.available_count}</span>
              </button>
            </li>
          ))}
          {countries && visible.length === 0 && <li className="px-3 py-2 text-[13px] text-muted">No matching country.</li>}
        </ul>
      </Panel>
    </aside>
  );
}

export function ResultsPanel<T>({
  data, error, loading, noun, countryName, filtered, onClear, page, pageSize, onPage, emptyHint, children,
}: {
  data: { items: T[]; total: number } | null;
  error: ApiError | null;
  loading: boolean;
  noun: [string, string];
  countryName?: string;
  filtered: boolean;
  onClear: () => void;
  page: number;
  pageSize: number;
  onPage: (p: number) => void;
  emptyHint: string;
  children: (items: T[]) => ReactNode;
}) {
  return (
    <Panel padded={false}>
      <div className="flex items-center justify-between border-b border-line px-5 py-3 text-[13px] text-muted">
        <span>
          {data ? `${data.total} ${data.total === 1 ? noun[0] : noun[1]}` : "\u00a0"}
          {countryName && ` in ${countryName}`}
        </span>
        {filtered && <Button size="sm" variant="ghost" onClick={onClear}>Clear filters</Button>}
      </div>
      {error ? (
        <div className="p-5"><ErrorText>{error.message}</ErrorText></div>
      ) : loading && !data ? (
        <Loading />
      ) : data && data.items.length === 0 ? (
        <EmptyState title={`No ${noun[1]} match these filters`}>{emptyHint}</EmptyState>
      ) : data ? (
        <>
          {children(data.items)}
          <Pagination page={page} pageSize={pageSize} total={data.total} onPage={onPage} />
        </>
      ) : null}
    </Panel>
  );
}

/** Small "label: value" spec cell used in product rows and cards. */
export function Spec({ label, children, className }: { label: string; children: ReactNode; className?: string }) {
  return (
    <div className={cx("min-w-0", className)}>
      <dt className="text-[11px] text-muted">{label}</dt>
      <dd className="truncate text-[13px]">{children}</dd>
    </div>
  );
}

export function Availability({ inStock, label }: { inStock: boolean; label: string }) {
  return (
    <span className={cx("inline-flex items-center gap-1.5 text-xs", inStock ? "text-ok" : "text-muted")}>
      <span className={cx("h-1.5 w-1.5 rounded-full", inStock ? "bg-ok" : "bg-line-strong")} />
      {label}
    </span>
  );
}
