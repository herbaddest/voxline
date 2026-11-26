"use client";

import Link from "next/link";
import { use, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { RequireAuth } from "@/components/require-auth";
import { ConnectionBadge, NumberStatusBadge } from "@/components/status";
import { Button, Container, Dl, EmptyState, ErrorText, IsoTag, Loading, Notice, Panel, PanelHeader } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { DELIVERY_LABEL, NUMBER_TYPE_LABEL, credits, date, dateTime, modeText, prettyNumber } from "@/lib/format";
import { useApi } from "@/lib/use-api";
import type { MyNumber } from "@/lib/types";

type Features = { sms: { available: boolean; reason: string | null }; voice: { available: boolean; reason: string | null } };
type Message = { id: number; sender: string; body: string; received_at: string };
type Call = { id: number; direction: string; counterparty: string; status: string; duration_seconds: number; started_at: string };

function Inbox({ id, available, reason, tick }: { id: number; available: boolean; reason: string | null; tick: number }) {
  const msgs = useApi<Message[]>(available ? `/api/my-services/numbers/${id}/messages?t=${tick}` : null);
  if (!available) return <EmptyState title="SMS inbox unavailable">{reason}</EmptyState>;
  if (msgs.loading && !msgs.data) return <Loading />;
  if (!msgs.data?.length) return <EmptyState title="No messages yet">Codes and messages for this order will appear here.</EmptyState>;
  return (
    <ul className="divide-y divide-line">
      {msgs.data.map((m) => (
        <li key={m.id} className="px-5 py-3">
          <div className="flex justify-between text-[13px]"><span className="font-medium">{m.sender}</span><span className="text-muted">{dateTime(m.received_at)}</span></div>
          <p className="mt-1 text-sm whitespace-pre-wrap">{m.body}</p>
        </li>
      ))}
    </ul>
  );
}

function Calls({ id, available, reason }: { id: number; available: boolean; reason: string | null }) {
  const calls = useApi<Call[]>(available ? `/api/my-services/numbers/${id}/calls` : null);
  if (!available) return <EmptyState title="Calls unavailable">{reason}</EmptyState>;
  if (calls.loading) return <Loading />;
  if (!calls.data?.length) return <EmptyState title="No calls yet" />;
  return (
    <ul className="divide-y divide-line">
      {calls.data.map((c) => (
        <li key={c.id} className="flex justify-between px-5 py-3 text-sm">
          <span>{c.direction === "inbound" ? "From" : "To"} {c.counterparty}</span>
          <span className="text-muted">{c.status} · {Math.round(c.duration_seconds / 60)} min · {dateTime(c.started_at)}</span>
        </li>
      ))}
    </ul>
  );
}

function Remaining({ until }: { until: string }) {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const t = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(t);
  }, []);
  const s = Math.max(0, Math.floor((new Date(until).getTime() - now) / 1000));
  return <span className="tabular">{Math.floor(s / 60)}:{String(s % 60).padStart(2, "0")}</span>;
}

/** The screen a customer lands on right after paying for an activation: the number, a countdown and the code when it arrives. */
function WaitingForCode({ num, onChanged }: { num: MyNumber; onChanged: () => void }) {
  const router = useRouter();
  const [copied, setCopied] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const local = num.number.startsWith(num.country.dial_code) ? num.number.slice(num.country.dial_code.length) : num.number;

  async function copy(text: string) {
    try {
      await navigator.clipboard.writeText(text);
      setCopied(true);
      setTimeout(() => setCopied(false), 1500);
    } catch {
      /* clipboard blocked; the number is selectable */
    }
  }

  async function cancel() {
    if (!num.order_reference || !confirm("Cancel this number and get your credits back?")) return;
    setBusy(true);
    setError("");
    try {
      await api(`/api/orders/${num.order_reference}/cancel`, { method: "POST" });
      router.push(`/progress/${num.order_reference}`);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Could not cancel");
      setBusy(false);
      onChanged();
    }
  }

  return (
    <Panel className="mb-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <p className="text-[13px] text-muted">Use this number in {num.number_service ?? "the app"}</p>
          <div className="mt-1 flex flex-wrap items-center gap-2">
            <span className="font-mono text-2xl font-semibold tabular select-all">{prettyNumber(num.number, num.country.dial_code)}</span>
            <Button size="sm" variant="secondary" onClick={() => copy(num.number)}>{copied ? "Copied" : "Copy"}</Button>
            {local !== num.number && <Button size="sm" variant="ghost" onClick={() => copy(local)}>Copy without {num.country.dial_code}</Button>}
          </div>
        </div>
        {num.activation_expires_at && !num.code_received && (
          <div className="text-right">
            <p className="text-[13px] text-muted">Time left</p>
            <p className="text-2xl font-semibold"><Remaining until={num.activation_expires_at} /></p>
          </div>
        )}
      </div>
      <div className="mt-4 border-t border-line pt-4">
        {num.code_received ? (
          <p className="text-sm text-ok">Code received. It is shown in the inbox below.</p>
        ) : (
          <>
            <p className="flex items-center gap-2 text-sm">
              <span className="inline-block h-2 w-2 rounded-full bg-accent" aria-hidden />
              Waiting for the {num.delivery_method === "voice" ? "call" : "SMS"} with your code… this page updates by itself.
            </p>
            <p className="mt-1 text-xs text-muted">If no code arrives before the time runs out, your credits are refunded automatically.</p>
          </>
        )}
        {num.can_cancel && (
          <div className="mt-3">
            <Button size="sm" variant="danger" loading={busy} onClick={cancel}>Cancel & refund</Button>
          </div>
        )}
        <ErrorText>{error}</ErrorText>
      </div>
    </Panel>
  );
}

function NumberDetail({ id }: { id: string }) {
  const n = useApi<MyNumber>(`/api/my-services/numbers/${id}`);
  const f = useApi<Features>(`/api/my-services/numbers/${id}/features`);
  const [tick, setTick] = useState(0);
  const waiting = !!n.data && n.data.number_mode === "activation" && n.data.order_status === "active" && !n.data.code_received;

  // While waiting for a code, refresh the number and inbox every 5 seconds.
  useEffect(() => {
    if (!waiting) return;
    const t = setInterval(() => {
      setTick((x) => x + 1);
      n.reload();
    }, 5000);
    return () => clearInterval(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [waiting]);

  if (n.loading && !n.data) return <Loading />;
  if (n.error || !n.data) return <Container className="py-8"><ErrorText>{n.error?.status === 404 ? "Number not found." : n.error?.message}</ErrorText></Container>;
  const num = n.data;

  return (
    <Container className="max-w-4xl py-8">
      <Link href="/my-services?tab=numbers" className="text-[13px] text-muted hover:text-ink">← My Services</Link>
      <div className="mt-3 mb-6 flex flex-wrap items-center gap-2">
        <IsoTag iso={num.country.iso_code} />
        <h1 className="font-mono text-xl font-semibold tabular">{prettyNumber(num.number, num.country.dial_code)}</h1>
        <NumberStatusBadge status={num.status} />
        <ConnectionBadge status={num.connection_status} />
      </div>

      {num.number_mode === "activation" && num.order_status === "active" && <WaitingForCode num={num} onChanged={n.reload} />}

      {num.connection_status !== "connected" && (
        <Notice tone="warn" className="mb-6" title={num.telecom_connected ? "Not connected to a telecom network" : "Codes cannot be received yet"}>
          {num.telecom_connected
            ? "This number is assigned to you, but it cannot receive SMS or calls until it is connected. We will notify you when that changes."
            : "No telecom provider is connected to Voxline, so this number does not receive SMS or calls yet."}
          {num.number_mode === "activation" && num.activation_expires_at && num.order_status !== "active" && (
            <span className="mt-1 block">
              The activation window ends {dateTime(num.activation_expires_at)}. If no code has arrived by then, your credits are refunded.
            </span>
          )}
        </Notice>
      )}

      <div className="grid gap-6 md:grid-cols-[1fr_300px]">
        <div className="space-y-6">
          <Panel padded={false}>
            <PanelHeader
              title="SMS inbox"
              description={num.number_service_general === false && num.number_service ? `Only ${num.number_service} messages are shown.` : undefined}
            />
            {f.data ? <Inbox id={num.id} available={f.data.sms.available} reason={f.data.sms.reason} tick={tick} /> : <Loading />}
          </Panel>
          {num.voice_capable && (
            <Panel padded={false}>
              <PanelHeader title="Calls" />
              {f.data ? <Calls id={num.id} available={f.data.voice.available} reason={f.data.voice.reason} /> : <Loading />}
            </Panel>
          )}
        </div>
        <Panel className="h-fit">
          <Dl
            items={[
              ["Service", num.number_service ?? "—"],
              ["Use", modeText(num.number_mode, num.billing_period_days)],
              ["Code by", num.delivery_method ? DELIVERY_LABEL[num.delivery_method] : "SMS"],
              ["Country", num.country.name],
              ["Type", NUMBER_TYPE_LABEL[num.number_type]],
              ["Paid", num.paid_usd !== null && num.paid_amount !== null ? <span key="paid" className="tabular">{credits(num.paid_usd)}</span> : "—"],
              ["Purchased", date(num.assigned_at)],
              [num.number_mode === "activation" ? "Window ends" : "Expires", num.number_mode === "activation" ? dateTime(num.expires_at) : num.expires_at ? date(num.expires_at) : "No expiry"],
              ["Supports", [num.sms_capable && "SMS", num.voice_capable && "Voice"].filter(Boolean).join(", ") || "—"],
              ["Order", num.order_reference ? <Link key="o" href={`/progress/${num.order_reference}`} className="font-mono text-accent">{num.order_reference}</Link> : "—"],
            ]}
          />
          <p className="mt-4 text-xs leading-relaxed text-muted">
            {num.number_mode === "activation"
              ? "After the activation window the number is released. It is never given to another customer for the same service."
              : "Contact support if you need to extend the rental or change this number."}
          </p>
        </Panel>
      </div>
    </Container>
  );
}

export default function MyNumberPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  return (
    <RequireAuth>
      <NumberDetail id={id} />
    </RequireAuth>
  );
}
