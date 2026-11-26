"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";
import { api, ApiError } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import type { User } from "@/lib/types";
import { LogoMark } from "./logo";
import { Button, ErrorText, Field, Input, Panel } from "./ui";

function safeNext(next: string | null): string {
  return next && next.startsWith("/") && !next.startsWith("//") ? next : "/numbers";
}

export function AuthForm({ mode }: { mode: "login" | "register" }) {
  const router = useRouter();
  const params = useSearchParams();
  const next = safeNext(params.get("next"));
  const { setUser } = useAuth();
  const [form, setForm] = useState({ full_name: "", email: "", password: "" });
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    setBusy(true);
    try {
      const body = mode === "login" ? { email: form.email, password: form.password } : form;
      const res = await api<{ user: User }>(`/api/auth/${mode}`, { method: "POST", body });
      setUser(res.user);
      router.replace(next);
      router.refresh();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Something went wrong. Please try again.");
      setBusy(false);
    }
  }

  const isLogin = mode === "login";
  return (
    <div className="mx-auto w-full max-w-sm px-4 py-14">
      <div className="mb-6 flex flex-col items-center text-center">
        <LogoMark size={28} />
        <h1 className="mt-4 text-lg font-semibold">{isLogin ? "Sign in to Voxline" : "Create your Voxline account"}</h1>
        <p className="mt-1 text-[13px] text-muted">{isLogin ? "Welcome back." : "It takes less than a minute."}</p>
      </div>
      <Panel>
        <form onSubmit={submit} className="space-y-4">
          {!isLogin && (
            <Field label="Full name">
              <Input required autoComplete="name" value={form.full_name} onChange={(e) => setForm({ ...form, full_name: e.target.value })} />
            </Field>
          )}
          <Field label="Email">
            <Input required type="email" autoComplete="email" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} />
          </Field>
          <Field label="Password" hint={!isLogin ? "At least 8 characters, with letters and numbers." : undefined}>
            <Input
              required
              type="password"
              minLength={isLogin ? 1 : 8}
              autoComplete={isLogin ? "current-password" : "new-password"}
              value={form.password}
              onChange={(e) => setForm({ ...form, password: e.target.value })}
            />
          </Field>
          <ErrorText>{error}</ErrorText>
          <Button type="submit" className="w-full" loading={busy}>
            {isLogin ? "Sign in" : "Create account"}
          </Button>
        </form>
      </Panel>
      <p className="mt-4 text-center text-[13px] text-muted">
        {isLogin ? "New to Voxline? " : "Already have an account? "}
        <Link href={`/${isLogin ? "register" : "login"}${params.get("next") ? `?next=${encodeURIComponent(next)}` : ""}`} className="text-accent hover:text-accent-dark">
          {isLogin ? "Create an account" : "Sign in"}
        </Link>
      </p>
      {!isLogin && (
        <p className="mt-3 text-center text-xs text-muted">
          By creating an account you agree to the <Link href="/terms" className="underline">Terms</Link> and{" "}
          <Link href="/privacy" className="underline">Privacy Policy</Link>.
        </p>
      )}
    </div>
  );
}
