"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useEffect, useState } from "react";
import { api, ApiError } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import type { Money, NumberServiceDetail, ProxyProduct, RDPPlan, User } from "@/lib/types";
import { passwordOk } from "@/lib/password";
import { LogoMark } from "./logo";
import { PasswordChecklist, PasswordInput } from "./password-input";
import { Price } from "./price";
import { Button, ErrorText, Field, Input, Panel, cx } from "./ui";

type BuyingItem = { kind: string; name: string; usd: number; kes: number; from?: boolean };
const CHECKOUT_RE = /^\/checkout\/(number|proxy|rdp)\/([a-z0-9-]+)(?:\?(.*))?$/;
const ITEM_API = { proxy: "/api/proxies", rdp: "/api/rdps" } as const;
const ITEM_KIND = { proxy: "Proxy", rdp: "RDP server" } as const;

/** When the visitor came from a Buy / Select button, load what they were buying so the sign-in step has context. */
function useBuyingItem(next: string): BuyingItem | null {
  const [item, setItem] = useState<BuyingItem | null>(null);
  useEffect(() => {
    const m = CHECKOUT_RE.exec(next);
    if (!m) return;
    if (m[1] === "number") {
      const iso = new URLSearchParams(m[3] || "").get("country")?.toUpperCase();
      api<NumberServiceDetail>(`/api/number-services/${m[2]}`)
        .then((svc) => {
          const offer = svc.countries.find((c) => c.country.iso_code === iso);
          const prices = offer ? [offer.activation, offer.rental_7d, offer.rental_30d].filter((p): p is Money => !!p) : [];
          const low = prices.sort((a, b) => a.price_kes - b.price_kes)[0] ?? svc.from_price;
          if (!low) return setItem(null);
          setItem({ kind: "Virtual number", name: `${svc.name} number${offer ? ` · ${offer.country.name}` : ""}`, usd: low.price_usd, kes: low.price_kes, from: true });
        })
        .catch(() => setItem(null));
      return;
    }
    if (!/^\d+$/.test(m[2])) return;
    const type = m[1] as keyof typeof ITEM_API;
    api<ProxyProduct | RDPPlan>(`${ITEM_API[type]}/${m[2]}`)
      .then((it) => setItem({ kind: ITEM_KIND[type], name: it.name, usd: it.price_usd, kes: it.price_kes }))
      .catch(() => setItem(null));
  }, [next]);
  return item;
}

const RULES_ERROR = "Your password doesn't meet all the rules below the password box yet.";

const GOOGLE_ERRORS: Record<string, string> = {
  google_unavailable: "Google sign-in isn't available right now. Use your email and password instead.",
  google_cancelled: "Google sign-in was cancelled.",
  google_expired: "That Google sign-in took too long or was started in another tab. Please try again.",
  google_unverified: "Your Google account's email address isn't verified, so it can't be used here.",
  google_conflict: "This email is already linked to a different Google account. Use that Google account or your password.",
  google_suspended: "This account has been suspended. Contact support.",
  google_failed: "Google sign-in didn't work. Please try again.",
};

/** Whether "Continue with Google" is offered (the backend hides it until a Google client is configured). */
function useGoogleEnabled(): boolean {
  const [enabled, setEnabled] = useState(false);
  useEffect(() => {
    api<{ google: boolean }>("/api/auth/providers").then((p) => setEnabled(p.google)).catch(() => setEnabled(false));
  }, []);
  return enabled;
}

function GoogleLogo() {
  return (
    <svg width="18" height="18" viewBox="0 0 48 48" aria-hidden="true">
      <path fill="#FFC107" d="M43.6 20.5H42V20H24v8h11.3C33.7 32.7 29.2 36 24 36c-6.6 0-12-5.4-12-12s5.4-12 12-12c3.1 0 5.8 1.2 7.9 3.1l5.7-5.7C34 6.1 29.3 4 24 4 12.9 4 4 12.9 4 24s8.9 20 20 20 20-8.9 20-20c0-1.3-.1-2.4-.4-3.5z" />
      <path fill="#FF3D00" d="M6.3 14.7l6.6 4.8C14.7 15.1 19 12 24 12c3.1 0 5.8 1.2 7.9 3.1l5.7-5.7C34 6.1 29.3 4 24 4 16.3 4 9.7 8.3 6.3 14.7z" />
      <path fill="#4CAF50" d="M24 44c5.2 0 9.9-2 13.4-5.2l-6.2-5.2C29.2 35.1 26.7 36 24 36c-5.2 0-9.6-3.3-11.3-8l-6.5 5C9.5 39.6 16.2 44 24 44z" />
      <path fill="#1976D2" d="M43.6 20.5H42V20H24v8h11.3c-.8 2.2-2.2 4.2-4.1 5.6l6.2 5.2C37 39.2 44 34 44 24c0-1.3-.1-2.4-.4-3.5z" />
    </svg>
  );
}

function safeNext(next: string | null): string {
  return next && next.startsWith("/") && !next.startsWith("//") ? next : "/dashboard";
}

export function AuthForm({ mode }: { mode: "login" | "register" }) {
  const params = useSearchParams();
  const next = safeNext(params.get("next"));
  const buyingPath = CHECKOUT_RE.test(next);
  const buying = useBuyingItem(next);
  const nextQuery = params.get("next") ? `?next=${encodeURIComponent(next)}` : "";
  const { setUser } = useAuth();
  const [form, setForm] = useState({ full_name: "", email: "", password: "" });
  const googleEnabled = useGoogleEnabled();
  const [error, setError] = useState(GOOGLE_ERRORS[params.get("error") || ""] || "");
  const [busy, setBusy] = useState(false);
  const [googleBusy, setGoogleBusy] = useState(false);
  const googleHref = `/api/auth/google/start${params.get("next") ? `?next=${encodeURIComponent(next)}` : ""}`;

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    if (mode === "register" && !passwordOk(form.password)) {
      setError(RULES_ERROR);
      return;
    }
    setBusy(true);
    try {
      const body = mode === "login" ? { email: form.email, password: form.password } : form;
      const res = await api<{ user: User }>(`/api/auth/${mode}`, { method: "POST", body });
      setUser(res.user);
      // Full navigation: client-side caches may still hold the "signed out → /login" redirect for this page.
      window.location.replace(!params.get("next") && res.user.role === "admin" ? "/admin" : next);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Something went wrong. Please try again.");
      setBusy(false);
    }
  }

  const isLogin = mode === "login";
  return (
    <div className="mx-auto w-full max-w-sm px-4 pt-6 pb-14">
      <div className="mb-6 flex flex-col items-center text-center">
        <LogoMark size={28} />
        <h1 className="mt-4 text-lg font-semibold">
          {buyingPath ? (isLogin ? "Sign in to continue" : "Create an account to continue") : isLogin ? "Sign in to Voxline" : "Create your Voxline account"}
        </h1>
        <p className="mt-1 text-[13px] text-muted">
          {buyingPath
            ? "You need an account to buy. Afterwards you go straight back to checkout."
            : isLogin
              ? "Welcome back."
              : "It takes less than a minute."}
        </p>
      </div>
      {buying && (
        <div className="mb-4 flex items-start justify-between gap-3 rounded-md border border-line bg-panel px-4 py-3">
          <div className="min-w-0">
            <p className="text-xs text-muted">{buying.kind}</p>
            <p className="truncate text-sm font-medium">{buying.name}</p>
          </div>
          <div className="flex items-center gap-1.5">
            {buying.from && <span className="text-xs text-muted">from</span>}
            <Price usd={buying.usd} kes={buying.kes} size="sm" align="right" />
          </div>
        </div>
      )}
      <Panel>
        <div className="mb-5 grid grid-cols-2 rounded border border-line-strong bg-panel p-0.5 text-[13px]" role="tablist">
          {(["login", "register"] as const).map((m) => (
            <Link
              key={m}
              href={`/${m}${nextQuery}`}
              replace
              role="tab"
              aria-selected={mode === m}
              className={cx("rounded-sm py-1.5 text-center", mode === m ? "bg-subtle font-medium text-ink" : "text-muted hover:text-ink")}
            >
              {m === "login" ? "I have an account" : "I'm new here"}
            </Link>
          ))}
        </div>
        {googleEnabled && (
          <>
            <a
              href={googleHref}
              onClick={() => setGoogleBusy(true)}
              aria-disabled={googleBusy}
              className={cx(
                "flex h-10 w-full items-center justify-center gap-2.5 rounded border border-line-strong bg-white text-sm font-medium text-ink transition-colors hover:bg-subtle",
                googleBusy && "pointer-events-none opacity-60",
              )}
            >
              <GoogleLogo />
              {googleBusy ? "Opening Google…" : isLogin ? "Continue with Google" : "Sign up with Google"}
            </a>
            <div className="my-4 flex items-center gap-3 text-xs text-muted" aria-hidden="true">
              <span className="h-px flex-1 bg-line" />
              or with your email
              <span className="h-px flex-1 bg-line" />
            </div>
          </>
        )}
        <form onSubmit={submit} className="space-y-4">
          {!isLogin && (
            <Field label="Full name">
              <Input required autoComplete="name" value={form.full_name} onChange={(e) => setForm({ ...form, full_name: e.target.value })} />
            </Field>
          )}
          <Field label="Email">
            <Input required type="email" autoComplete="email" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} />
          </Field>
          <Field label="Password">
            <PasswordInput
              required
              autoComplete={isLogin ? "current-password" : "new-password"}
              value={form.password}
              onChange={(e) => { setForm({ ...form, password: e.target.value }); if (error === RULES_ERROR) setError(""); }}
            />
          </Field>
          {!isLogin && <PasswordChecklist password={form.password} />}
          <ErrorText>{error}</ErrorText>
          <Button type="submit" className="w-full" loading={busy}>
            {isLogin ? "Sign in" : "Create account"}
          </Button>
        </form>
      </Panel>
      {!isLogin && (
        <p className="mt-3 text-center text-xs text-muted">
          By creating an account you agree to the <Link href="/terms" className="underline">Terms</Link> and{" "}
          <Link href="/privacy" className="underline">Privacy Policy</Link>.
        </p>
      )}
    </div>
  );
}
