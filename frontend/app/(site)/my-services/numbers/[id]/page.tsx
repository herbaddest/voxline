"use client";

import Link from "next/link";
import { use } from "react";
import { RequireAuth } from "@/components/require-auth";
import { ConnectionBadge, NumberStatusBadge } from "@/components/status";
import { Container, Dl, EmptyState, ErrorText, IsoTag, Loading, Notice, Panel, PanelHeader } from "@/components/ui";
import { DELIVERY_LABEL, NUMBER_TYPE_LABEL, date, dateTime, modeText, prettyNumber } from "@/lib/format";
import { useApi } from "@/lib/use-api";
import type { MyNumber } from "@/lib/types";
import { Price } from "@/components/price";

type Features = { sms: { available: boolean; reason: string | null }; voice: { available: boolean; reason: string | null } };
type Message = { id: number; sender: string; body: string; received_at: string };
type Call = { id: number; direction: string; counterparty: string; status: string; duration_seconds: number; started_at: string };

function Inbox({ id, available, reason }: { id: number; available: boolean; reason: string | null }) {
  const msgs = useApi<Message[]>(available ? `/api/my-services/numbers/${id}/messages` : null);
  if (!available) return <EmptyState title="SMS inbox unavailable">{reason}</EmptyState>;
  if (msgs.loading) return <Loading />;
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

function NumberDetail({ id }: { id: string }) {
  const n = useApi<MyNumber>(`/api/my-services/numbers/${id}`);
  const f = useApi<Features>(`/api/my-services/numbers/${id}/features`);

  if (n.loading) return <Loading />;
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

      {num.connection_status !== "connected" && (
        <Notice tone="warn" className="mb-6" title={num.telecom_connected ? "Not connected to a telecom network" : "Codes cannot be received yet"}>
          {num.telecom_connected
            ? "This number is assigned to you, but it cannot receive SMS or calls until it is connected. We will notify you when that changes."
            : "No telecom provider is connected to Voxline, so this number does not receive SMS or calls yet."}
          {num.number_mode === "activation" && num.activation_expires_at && (
            <span className="mt-1 block">
              The activation window ends {dateTime(num.activation_expires_at)}. If no code has arrived by then, the payment is refunded to your wallet.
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
            {f.data ? <Inbox id={num.id} available={f.data.sms.available} reason={f.data.sms.reason} /> : <Loading />}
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
              ["Paid", num.paid_usd !== null && num.paid_amount !== null ? <Price key="paid" usd={num.paid_usd} kes={num.paid_amount} size="sm" align="right" /> : "—"],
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
