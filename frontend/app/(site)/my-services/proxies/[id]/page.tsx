"use client";

import Link from "next/link";
import { use, useState } from "react";
import { RequireAuth } from "@/components/require-auth";
import { CredentialReveal, SecretRow } from "@/components/services/credentials";
import { ServiceStatusBadge } from "@/components/status";
import { Button, Container, Dl, ErrorText, IsoTag, Loading, Notice, Panel, PanelHeader, Textarea } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { AUTH_LABEL, IP_TYPE_LABEL, IP_VERSION_LABEL, IPV6_NOTE, PROTOCOL_LABEL, ROTATION_LABEL, date, dateTime, duration, gb } from "@/lib/format";
import { useApi } from "@/lib/use-api";
import type { MyProxy, ProxyCredentials } from "@/lib/types";
import { Price } from "@/components/price";

function AllowedIPs({ proxy, onSaved }: { proxy: MyProxy; onSaved: (p: MyProxy) => void }) {
  const [value, setValue] = useState((proxy.allowed_ips || []).join("\n"));
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [saved, setSaved] = useState(false);
  const editable = proxy.service_status === "active" || proxy.service_status === "provisioning";

  async function save(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError("");
    setSaved(false);
    try {
      const ips = value.split(/[\s,]+/).map((v) => v.trim()).filter(Boolean);
      onSaved(await api<MyProxy>(`/api/my-services/proxies/${proxy.id}/allowed-ips`, { method: "PUT", body: { allowed_ips: ips } }));
      setSaved(true);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not save");
    } finally {
      setBusy(false);
    }
  }

  return (
    <Panel padded={false}>
      <PanelHeader title="Authorised IP addresses" description="Connections from these addresses are allowed without a password." />
      <form onSubmit={save} className="space-y-3 p-5">
        <Textarea
          rows={4}
          disabled={!editable}
          value={value}
          onChange={(e) => setValue(e.target.value)}
          placeholder={"41.90.12.34\n102.68.0.0/16"}
          className="font-mono text-[13px]"
          aria-label="Allowed IP addresses"
        />
        <p className="text-xs text-muted">One IPv4/IPv6 address or CIDR range per line, up to 10.{proxy.service_status === "active" && " Changes are applied by our team, usually within a few hours."}</p>
        <ErrorText>{error}</ErrorText>
        {saved && <Notice tone="ok">Whitelist saved.</Notice>}
        {editable && <Button type="submit" size="sm" loading={busy}>Save whitelist</Button>}
      </form>
    </Panel>
  );
}

function ProxyDetail({ id }: { id: string }) {
  const { data: p, error, loading, setData } = useApi<MyProxy>(`/api/my-services/proxies/${id}`);
  if (loading) return <Loading />;
  if (error || !p) return <Container className="py-8"><ErrorText>{error?.status === 404 ? "Proxy not found." : error?.message}</ErrorText></Container>;

  return (
    <Container className="max-w-4xl py-8">
      <Link href="/my-services?tab=proxies" className="text-[13px] text-muted hover:text-ink">← My Proxies</Link>
      <div className="mt-3 mb-6 flex flex-wrap items-center gap-2">
        <IsoTag iso={p.country_iso} />
        <h1 className="text-xl font-semibold">{p.product_name}</h1>
        <ServiceStatusBadge status={p.service_status} />
      </div>
      <div className="grid gap-6 md:grid-cols-[1fr_300px]">
        <div className="space-y-6">
          <Panel padded={false}>
            <PanelHeader title="Connection details" />
            <div className="p-5">
              <CredentialReveal<ProxyCredentials>
                endpoint={`/api/my-services/proxies/${p.id}/credentials`}
                available={p.credentials_available}
                status={p.service_status}
                render={(c) => (
                  <>
                    <SecretRow label="Host" value={c.host} />
                    <SecretRow label="Port" value={String(c.port)} />
                    {c.username && <SecretRow label="Username" value={c.username} />}
                    {c.password && <SecretRow label="Password" value={c.password} secret />}
                    <SecretRow label="Connection string" value={c.connection_string} secret={!!c.password} />
                  </>
                )}
              />
              {p.delivery_note && p.service_status === "active" && (
                <Notice tone="neutral" className="mt-4" title="Instructions">{p.delivery_note}</Notice>
              )}
            </div>
          </Panel>
          {p.ip_version === "ipv6" && <Notice tone="warn" title="IPv6 compatibility">{IPV6_NOTE}</Notice>}
          {p.auth_method !== "user_pass" && <AllowedIPs proxy={p} onSaved={setData} />}
        </div>
        <Panel className="h-fit">
          <Dl
            items={[
              ["Location", [p.city, p.country_name].filter(Boolean).join(", ")],
              ["Protocol", PROTOCOL_LABEL[p.protocol]],
              ["IP type", `${IP_TYPE_LABEL[p.ip_type]} · ${IP_VERSION_LABEL[p.ip_version]}`],
              ["Rotation", ROTATION_LABEL[p.rotation]],
              ["Authentication", AUTH_LABEL[p.auth_method]],
              ["Bandwidth", gb(p.bandwidth_gb)],
              ["Paid", p.paid_usd !== null && p.paid_amount !== null ? <Price key="paid" usd={p.paid_usd} kes={p.paid_amount} size="sm" align="right" /> : "—"],
              ["Period", duration(p.duration_days)],
              ["Activated", dateTime(p.activated_at)],
              ["Expires", date(p.expires_at)],
              ["Order", p.order_reference ? <Link key="o" href={`/progress/${p.order_reference}`} className="font-mono text-[13px] text-accent">{p.order_reference}</Link> : "—"],
            ]}
          />
        </Panel>
      </div>
    </Container>
  );
}

export default function MyProxyPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  return <RequireAuth><ProxyDetail id={id} /></RequireAuth>;
}
