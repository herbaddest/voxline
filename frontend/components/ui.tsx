import Link from "next/link";
import type { ButtonHTMLAttributes, InputHTMLAttributes, ReactNode, SelectHTMLAttributes, TextareaHTMLAttributes } from "react";

export function cx(...c: (string | false | null | undefined)[]) {
  return c.filter(Boolean).join(" ");
}

/* ---------------------------------------------------------------- buttons */
type Variant = "primary" | "secondary" | "ghost" | "danger";
const variants: Record<Variant, string> = {
  primary: "bg-accent text-white border border-accent hover:bg-accent-dark hover:border-accent-dark",
  secondary: "bg-panel text-ink border border-line-strong hover:bg-subtle",
  ghost: "bg-transparent text-ink border border-transparent hover:bg-subtle",
  danger: "bg-panel text-bad border border-line-strong hover:bg-bad-soft",
};
const sizes = { sm: "h-8 px-3 text-[13px]", md: "h-9 px-4 text-sm" };

export function Button({
  variant = "primary",
  size = "md",
  className,
  loading,
  children,
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: Variant; size?: "sm" | "md"; loading?: boolean }) {
  return (
    <button
      {...props}
      disabled={props.disabled || loading}
      className={cx(
        "inline-flex items-center justify-center gap-2 rounded font-medium whitespace-nowrap transition-colors disabled:cursor-not-allowed disabled:opacity-50",
        variants[variant],
        sizes[size],
        className,
      )}
    >
      {loading ? "Please wait…" : children}
    </button>
  );
}

export function ButtonLink({
  href,
  variant = "primary",
  size = "md",
  className,
  children,
}: {
  href: string;
  variant?: Variant;
  size?: "sm" | "md";
  className?: string;
  children: ReactNode;
}) {
  return (
    <Link
      href={href}
      className={cx("inline-flex items-center justify-center gap-2 rounded font-medium whitespace-nowrap transition-colors", variants[variant], sizes[size], className)}
    >
      {children}
    </Link>
  );
}

/* ---------------------------------------------------------------- forms */
const field =
  "w-full h-9 rounded border border-line-strong bg-panel px-3 text-sm text-ink placeholder:text-muted/70 focus:border-accent focus:outline-none disabled:bg-subtle";

export function Input(props: InputHTMLAttributes<HTMLInputElement>) {
  return <input {...props} className={cx(field, props.className)} />;
}

export function Select({ children, ...props }: SelectHTMLAttributes<HTMLSelectElement>) {
  return (
    <select {...props} className={cx(field, "pr-8", props.className)}>
      {children}
    </select>
  );
}

export function Textarea(props: TextareaHTMLAttributes<HTMLTextAreaElement>) {
  return <textarea {...props} className={cx(field, "h-auto min-h-20 py-2", props.className)} />;
}

export function Field({ label, hint, children, className }: { label: string; hint?: ReactNode; children: ReactNode; className?: string }) {
  return (
    <label className={cx("block", className)}>
      <span className="mb-1.5 block text-[13px] font-medium text-ink">{label}</span>
      {children}
      {hint && <span className="mt-1 block text-xs text-muted">{hint}</span>}
    </label>
  );
}

export function Checkbox({ label, ...props }: InputHTMLAttributes<HTMLInputElement> & { label: string }) {
  return (
    <label className="inline-flex items-center gap-2 text-sm">
      <input type="checkbox" {...props} className="h-4 w-4 accent-[#777b63]" />
      {label}
    </label>
  );
}

/* ---------------------------------------------------------------- layout */
export function Panel({ children, className, padded = true }: { children: ReactNode; className?: string; padded?: boolean }) {
  return <div className={cx("rounded-md border border-line bg-panel", padded && "p-5", className)}>{children}</div>;
}

export function PanelHeader({ title, action, description }: { title: string; action?: ReactNode; description?: ReactNode }) {
  return (
    <div className="flex items-start justify-between gap-4 border-b border-line px-5 py-3.5">
      <div>
        <h2 className="text-[15px] font-semibold">{title}</h2>
        {description && <p className="mt-0.5 text-[13px] text-muted">{description}</p>}
      </div>
      {action}
    </div>
  );
}

export function PageHeader({ title, description, action }: { title: string; description?: ReactNode; action?: ReactNode }) {
  return (
    <div className="mb-6 flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
      <div>
        <h1 className="text-xl font-semibold tracking-tight">{title}</h1>
        {description && <p className="mt-1 text-muted">{description}</p>}
      </div>
      {action}
    </div>
  );
}

export function Container({ children, className }: { children: ReactNode; className?: string }) {
  return <div className={cx("mx-auto w-full max-w-6xl px-4 sm:px-6", className)}>{children}</div>;
}

/* ---------------------------------------------------------------- feedback */
type Tone = "neutral" | "ok" | "warn" | "bad" | "info" | "accent";
const tones: Record<Tone, string> = {
  neutral: "bg-subtle text-muted border-line",
  ok: "bg-ok-soft text-ok border-[#dbe2d3]",
  warn: "bg-warn-soft text-warn border-[#ece0c3]",
  bad: "bg-bad-soft text-bad border-[#ecd6d1]",
  info: "bg-info-soft text-info border-[#e1e3e3]",
  accent: "bg-accent-soft text-accent-dark border-[#dfe1d4]",
};

export function Badge({ tone = "neutral", children, className }: { tone?: Tone; children: ReactNode; className?: string }) {
  return (
    <span className={cx("inline-flex items-center gap-1 rounded-sm border px-1.5 py-px text-xs font-medium whitespace-nowrap", tones[tone], className)}>
      {children}
    </span>
  );
}

export function Notice({ tone = "info", title, children, className }: { tone?: Tone; title?: string; children?: ReactNode; className?: string }) {
  return (
    <div className={cx("rounded border px-4 py-3 text-[13px]", tones[tone], className)}>
      {title && <p className="font-semibold">{title}</p>}
      {children && <div className={cx(title && "mt-0.5", "leading-relaxed")}>{children}</div>}
    </div>
  );
}

export function ErrorText({ children }: { children?: ReactNode }) {
  if (!children) return null;
  return <p className="rounded border border-[#ecd6d1] bg-bad-soft px-3 py-2 text-[13px] text-bad">{children}</p>;
}

export function Loading({ label = "Loading…" }: { label?: string }) {
  return <p className="py-10 text-center text-[13px] text-muted">{label}</p>;
}

export function EmptyState({ title, children, action }: { title: string; children?: ReactNode; action?: ReactNode }) {
  return (
    <div className="px-6 py-14 text-center">
      <p className="font-medium">{title}</p>
      {children && <p className="mx-auto mt-1 max-w-md text-[13px] text-muted">{children}</p>}
      {action && <div className="mt-5">{action}</div>}
    </div>
  );
}

export function Dl({ items }: { items: [string, ReactNode][] }) {
  return (
    <dl className="divide-y divide-line">
      {items.map(([k, v]) => (
        <div key={k} className="flex items-start justify-between gap-4 py-2.5 text-sm">
          <dt className="text-muted">{k}</dt>
          <dd className="text-right">{v}</dd>
        </div>
      ))}
    </dl>
  );
}

export function Pagination({ page, pageSize, total, onPage }: { page: number; pageSize: number; total: number; onPage: (p: number) => void }) {
  const pages = Math.max(1, Math.ceil(total / pageSize));
  if (pages <= 1) return null;
  return (
    <div className="flex items-center justify-between border-t border-line px-5 py-3 text-[13px] text-muted">
      <span>
        Page {page} of {pages} · {total} total
      </span>
      <div className="flex gap-2">
        <Button size="sm" variant="secondary" disabled={page <= 1} onClick={() => onPage(page - 1)}>
          Previous
        </Button>
        <Button size="sm" variant="secondary" disabled={page >= pages} onClick={() => onPage(page + 1)}>
          Next
        </Button>
      </div>
    </div>
  );
}

/* ---------------------------------------------------------------- tables */
export function Table({ children }: { children: ReactNode }) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full border-collapse text-sm">{children}</table>
    </div>
  );
}
export function Th({ children, className }: { children?: ReactNode; className?: string }) {
  return <th className={cx("border-b border-line bg-[#fbfaf8] px-4 py-2.5 text-left text-xs font-medium text-muted", className)}>{children}</th>;
}
export function Td({ children, className }: { children?: ReactNode; className?: string }) {
  return <td className={cx("border-b border-line px-4 py-3 align-middle", className)}>{children}</td>;
}

// Admin console only: the raw ISO code next to a country name.
export function IsoCode({ iso }: { iso: string | null | undefined }) {
  if (!iso) return null;
  return (
    <span className="inline-flex h-5 min-w-7 items-center justify-center rounded-sm border border-line bg-subtle px-1 font-mono text-[11px] font-medium text-muted">
      {iso}
    </span>
  );
}

// Customer pages: countries are always written out (USA, UK, Australia …), never as bare ISO codes.
const COUNTRY_SHORT: Record<string, string> = { US: "USA", GB: "UK", AE: "UAE" };
let regionNames: Intl.DisplayNames | null = null;
export function countryLabel(iso: string | null | undefined): string {
  if (!iso) return "";
  const code = iso.toUpperCase();
  if (COUNTRY_SHORT[code]) return COUNTRY_SHORT[code];
  try {
    regionNames ??= new Intl.DisplayNames(["en"], { type: "region" });
    return regionNames.of(code) ?? code;
  } catch {
    return code;
  }
}

export function IsoTag({ iso }: { iso: string | null | undefined }) {
  if (!iso) return null;
  return (
    <span className="inline-flex h-5 items-center whitespace-nowrap rounded-sm border border-line bg-subtle px-1.5 text-[11px] font-medium text-muted">
      {countryLabel(iso)}
    </span>
  );
}
