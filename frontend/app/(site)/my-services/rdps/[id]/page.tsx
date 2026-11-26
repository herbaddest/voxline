"use client";

import Link from "next/link";
import { use } from "react";
import { RequireAuth } from "@/components/require-auth";
import { CredentialReveal, SecretRow } from "@/components/services/credentials";
import { ServiceStatusBadge } from "@/components/status";
import { Container, Dl, ErrorText, IsoTag, Loading, Notice, Panel, PanelHeader } from "@/components/ui";
import { date, dateTime, duration, gb } from "@/lib/format";
import { useApi } from "@/lib/use-api";
import type { MyRDP, RDPCredentials } from "@/lib/types";
import { Price } from "@/components/price";

function RDPDetail({ id }: { id: string }) {
  const { data: r, error, loading } = useApi<MyRDP>(`/api/my-services/rdps/${id}`);
  if (loading) return <Loading />;
  if (error || !r) return <Container className="py-8"><ErrorText>{error?.status === 404 ? "Server not found." : error?.message}</ErrorText></Container>;

  return (
    <Container className="max-w-4xl py-8">
      <Link href="/my-services?tab=rdps" className="text-[13px] text-muted hover:text-ink">← My RDPs</Link>
      <div className="mt-3 mb-6 flex flex-wrap items-center gap-2">
        <IsoTag iso={r.country_iso} />
        <h1 className="text-xl font-semibold">{r.plan_name}</h1>
        <ServiceStatusBadge status={r.service_status} />
      </div>
      <div className="grid gap-6 md:grid-cols-[1fr_300px]">
        <Panel padded={false} className="h-fit">
          <PanelHeader title="Login details" />
          <div className="p-5">
            <CredentialReveal<RDPCredentials>
              endpoint={`/api/my-services/rdps/${r.id}/credentials`}
              available={r.credentials_available}
              status={r.service_status}
              render={(c) => (
                <>
                  <SecretRow label={r.os_family === "windows" ? "Computer" : "Host"} value={c.port === 3389 ? c.host : `${c.host}:${c.port}`} />
                  <SecretRow label="Username" value={c.username} />
                  <SecretRow label="Password" value={c.password} secret />
                </>
              )}
            />
            {r.service_status === "active" && (
              <p className="mt-4 text-[13px] leading-relaxed text-muted">
                {r.os_family === "windows"
                  ? "On Windows, open Remote Desktop Connection (mstsc). On macOS, use Windows App. On Linux, use Remmina."
                  : "Connect with any RDP client (Remmina, Windows App, mstsc), or over SSH if your plan includes it."}{" "}
                Change the password after your first login.
              </p>
            )}
            {r.delivery_note && r.service_status === "active" && <Notice tone="neutral" className="mt-4" title="Instructions">{r.delivery_note}</Notice>}
          </div>
        </Panel>
        <Panel className="h-fit">
          <Dl
            items={[
              ["Location", [r.location, r.country_name].filter(Boolean).join(", ")],
              ["Operating system", r.os_name],
              ["CPU", `${r.cpu_cores} vCPU`],
              ["RAM", `${r.ram_gb} GB`],
              ["Storage", `${r.storage_gb} GB ${r.storage_type}`],
              ["Bandwidth", gb(r.bandwidth_gb)],
              ["Access", r.admin_access ? "Administrator" : "Standard user"],
              ["Paid", r.paid_usd !== null && r.paid_amount !== null ? <Price key="paid" usd={r.paid_usd} kes={r.paid_amount} size="sm" align="right" /> : "—"],
              ["Period", duration(r.duration_days)],
              ["Activated", dateTime(r.activated_at)],
              ["Expires", date(r.expires_at)],
              ["Order", r.order_reference ? <Link key="o" href={`/progress/${r.order_reference}`} className="font-mono text-[13px] text-accent">{r.order_reference}</Link> : "—"],
            ]}
          />
        </Panel>
      </div>
    </Container>
  );
}

export default function MyRDPPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  return <RequireAuth><RDPDetail id={id} /></RequireAuth>;
}
