"use client";

import Link from "next/link";
import { useState } from "react";
import { PasswordChecklist, PasswordInput } from "@/components/password-input";
import { RequireAuth } from "@/components/require-auth";
import { Badge, Button, Container, Dl, EmptyState, ErrorText, Field, Input, Loading, Notice, PageHeader, Panel, PanelHeader, cx } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { date, relative } from "@/lib/format";
import { passwordOk } from "@/lib/password";
import { useApi } from "@/lib/use-api";
import type { Notification, Page, User } from "@/lib/types";

function Profile() {
  const { user, setUser } = useAuth();
  const [form, setForm] = useState({ full_name: user!.full_name, phone: user!.phone || "" });
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const [busy, setBusy] = useState(false);

  async function save(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setMsg(null);
    try {
      setUser(await api<User>("/api/account", { method: "PATCH", body: { full_name: form.full_name, phone: form.phone || null } }));
      setMsg({ ok: true, text: "Profile saved." });
    } catch (err) {
      setMsg({ ok: false, text: err instanceof ApiError ? err.message : "Could not save" });
    } finally {
      setBusy(false);
    }
  }

  return (
    <Panel padded={false}>
      <PanelHeader title="Profile" />
      <form onSubmit={save} className="space-y-4 p-5">
        <Field label="Full name"><Input required minLength={2} value={form.full_name} onChange={(e) => setForm({ ...form, full_name: e.target.value })} /></Field>
        <Field label="Email" hint="Contact support to change your email address."><Input value={user!.email} disabled /></Field>
        <Field label="Contact phone" hint="Optional. Used only by support."><Input value={form.phone} placeholder="+254…" onChange={(e) => setForm({ ...form, phone: e.target.value })} /></Field>
        {msg && (msg.ok ? <Notice tone="ok">{msg.text}</Notice> : <ErrorText>{msg.text}</ErrorText>)}
        <Button type="submit" loading={busy}>Save changes</Button>
      </form>
    </Panel>
  );
}

function PasswordForm() {
  const { user, refresh } = useAuth();
  const hasPassword = user!.has_password !== false;
  const [form, setForm] = useState({ current_password: "", new_password: "" });
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const [busy, setBusy] = useState(false);

  async function save(e: React.FormEvent) {
    e.preventDefault();
    setMsg(null);
    if (!passwordOk(form.new_password)) {
      setMsg({ ok: false, text: "The new password doesn't meet all the rules yet." });
      return;
    }
    setBusy(true);
    try {
      const body = hasPassword ? form : { new_password: form.new_password };
      const r = await api<{ detail: string }>("/api/account/password", { method: "POST", body });
      setMsg({ ok: true, text: hasPassword ? r.detail : "Password set. You can now also sign in with your email and password." });
      setForm({ current_password: "", new_password: "" });
      await refresh();
    } catch (err) {
      setMsg({ ok: false, text: err instanceof ApiError ? err.message : "Could not update password" });
    } finally {
      setBusy(false);
    }
  }

  return (
    <Panel padded={false}>
      <PanelHeader
        title="Password"
        description={hasPassword ? undefined : "You sign in with Google. Set a password if you also want to sign in with your email."}
      />
      <form onSubmit={save} className="space-y-4 p-5">
        {hasPassword && (
          <Field label="Current password">
            <PasswordInput required autoComplete="current-password" value={form.current_password} onChange={(e) => setForm({ ...form, current_password: e.target.value })} />
          </Field>
        )}
        <div>
          <Field label={hasPassword ? "New password" : "Password"}>
            <PasswordInput required autoComplete="new-password" value={form.new_password} onChange={(e) => { setForm({ ...form, new_password: e.target.value }); if (msg && !msg.ok) setMsg(null); }} />
          </Field>
          <PasswordChecklist password={form.new_password} />
        </div>
        {msg && (msg.ok ? <Notice tone="ok">{msg.text}</Notice> : <ErrorText>{msg.text}</ErrorText>)}
        <Button type="submit" variant="secondary" loading={busy}>{hasPassword ? "Update password" : "Set password"}</Button>
      </form>
    </Panel>
  );
}

function Notifications() {
  const { data, loading, reload } = useApi<Page<Notification>>("/api/account/notifications?page_size=10");
  const unread = data?.items.some((n) => !n.is_read);
  return (
    <Panel padded={false}>
      <PanelHeader
        title="Notifications"
        action={unread ? <Button size="sm" variant="ghost" onClick={async () => { await api("/api/account/notifications/read-all", { method: "POST" }); reload(); }}>Mark all read</Button> : undefined}
      />
      {loading && !data ? <Loading /> : !data?.items.length ? <EmptyState title="No notifications" /> : (
        <ul className="divide-y divide-line">
          {data.items.map((n) => (
            <li key={n.id} className={cx("px-5 py-3", !n.is_read && "bg-[#fbfaf8]")}>
              <div className="flex items-start justify-between gap-3">
                <p className="text-sm font-medium">{!n.is_read && <span className="mr-1.5 inline-block h-1.5 w-1.5 -translate-y-0.5 rounded-full bg-accent" />}{n.title}</p>
                <span className="text-xs whitespace-nowrap text-muted">{relative(n.created_at)}</span>
              </div>
              <p className="mt-0.5 text-[13px] text-muted">{n.body}</p>
              {n.link && <Link href={n.link} className="mt-1 inline-block text-[13px] text-accent">View</Link>}
            </li>
          ))}
        </ul>
      )}
    </Panel>
  );
}

function AccountView() {
  const { user } = useAuth();
  const [busy, setBusy] = useState(false);
  return (
    <Container className="py-8">
      <PageHeader title="Account" description="Your profile, security and notifications." />
      <div className="grid gap-6 lg:grid-cols-[1fr_340px]">
        <div className="space-y-6">
          <Profile />
          <PasswordForm />
        </div>
        <div className="space-y-6">
          <Panel>
            <Dl items={[["Account type", user!.role === "admin" ? <Badge key="r" tone="accent">Administrator</Badge> : "Customer"], ["Google sign-in", user!.google_linked ? <Badge key="g" tone="ok">Connected</Badge> : "Not connected"], ["Member since", date(user!.created_at)], ["Last sign-in", relative(user!.last_login_at)]]} />
            <div className="mt-4 flex flex-wrap gap-2 border-t border-line pt-4">
              <Button variant="secondary" size="sm" loading={busy} onClick={async () => { setBusy(true); await api("/api/auth/logout-all", { method: "POST" }); window.location.href = "/login"; }}>
                Sign out everywhere
              </Button>
            </div>
          </Panel>
          <Notifications />
        </div>
      </div>
    </Container>
  );
}

export default function AccountPage() {
  return (
    <RequireAuth>
      <AccountView />
    </RequireAuth>
  );
}
