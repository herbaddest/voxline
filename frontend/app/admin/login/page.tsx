"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState } from "react";
import { BackButton } from "@/components/back-button";
import { LogoFull } from "@/components/logo";
import { PasswordInput } from "@/components/password-input";
import { Button, ErrorText, Field, Input, Loading, Notice, Panel } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import type { User } from "@/lib/types";

function safeNext(next: string | null): string {
  return next && next.startsWith("/admin") && !next.startsWith("/admin/login") ? next : "/admin";
}

function AdminLogin() {
  const params = useSearchParams();
  const next = safeNext(params.get("next"));
  const { user, loading, logout } = useAuth();
  const [form, setForm] = useState({ email: "", password: "" });
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  // Already signed in as an admin: go straight to the console.
  useEffect(() => {
    if (user?.role === "admin") window.location.replace(next);
  }, [user, next]);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    setBusy(true);
    try {
      const res = await api<{ user: User }>("/api/auth/login", { method: "POST", body: form });
      if (res.user.role !== "admin") {
        await api("/api/auth/logout", { method: "POST" }).catch(() => undefined);
        setError("This account does not have admin access.");
        setBusy(false);
        return;
      }
      window.location.replace(next);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Something went wrong. Please try again.");
      setBusy(false);
    }
  }

  if (loading || user?.role === "admin") return <Loading />;

  return (
    <div className="mx-auto w-full max-w-sm px-4 pt-6 pb-16">
      <BackButton fallback="/" />
      <div className="mt-6 mb-6 flex flex-col items-center text-center">
        <LogoFull height={28} />
        <h1 className="mt-5 text-lg font-semibold">Admin console</h1>
        <p className="mt-1 text-[13px] text-muted">Sign in with an administrator account.</p>
      </div>
      {user ? (
        <Panel>
          <Notice tone="warn" title="No admin access">
            You are signed in as {user.email}, which is a customer account.
          </Notice>
          <div className="mt-4 flex gap-2">
            <Button variant="secondary" className="flex-1" onClick={logout}>Sign out</Button>
            <Link href="/dashboard" className="flex-1 rounded border border-line-strong px-3 py-2 text-center text-sm hover:bg-subtle">Go to dashboard</Link>
          </div>
        </Panel>
      ) : (
        <Panel>
          <form onSubmit={submit} className="space-y-4">
            <Field label="Email">
              <Input required type="email" autoComplete="username" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} />
            </Field>
            <Field label="Password">
              <PasswordInput required autoComplete="current-password" value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} />
            </Field>
            <ErrorText>{error}</ErrorText>
            <Button type="submit" className="w-full" loading={busy}>Sign in</Button>
          </form>
        </Panel>
      )}
    </div>
  );
}

export default function AdminLoginPage() {
  return (
    <main className="flex-1">
      <Suspense fallback={<Loading />}>
        <AdminLogin />
      </Suspense>
    </main>
  );
}
