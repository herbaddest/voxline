"use client";

import { useEffect, useState } from "react";
import { Button, ErrorText, Notice } from "@/components/ui";
import { api, ApiError } from "@/lib/api";

function CopyButton({ value }: { value: string }) {
  const [copied, setCopied] = useState(false);
  return (
    <button
      type="button"
      className="shrink-0 text-[12px] text-accent hover:text-accent-dark"
      onClick={async () => {
        try {
          await navigator.clipboard.writeText(value);
          setCopied(true);
          setTimeout(() => setCopied(false), 1500);
        } catch {
          /* clipboard blocked: the value is still selectable */
        }
      }}
    >
      {copied ? "Copied" : "Copy"}
    </button>
  );
}

export function SecretRow({ label, value, secret = false }: { label: string; value: string; secret?: boolean }) {
  const [shown, setShown] = useState(!secret);
  return (
    <div className="flex items-center justify-between gap-3 py-2.5 text-sm">
      <span className="shrink-0 text-muted">{label}</span>
      <span className="flex min-w-0 items-center gap-3">
        <code className="truncate font-mono text-[13px]" title={shown ? value : undefined}>{shown ? value : "••••••••••"}</code>
        {secret && (
          <button type="button" className="shrink-0 text-[12px] text-muted hover:text-ink" onClick={() => setShown((s) => !s)}>
            {shown ? "Hide" : "Show"}
          </button>
        )}
        <CopyButton value={value} />
      </span>
    </div>
  );
}

const AUTO_HIDE_MS = 5 * 60 * 1000;

/**
 * Fetches access details on demand from the owner-only endpoint. Nothing is fetched until the user asks,
 * nothing is persisted client-side, and the values are cleared after a few minutes or when leaving the page.
 */
export function CredentialReveal<T>({
  endpoint, available, status, render,
}: {
  endpoint: string;
  available: boolean;
  status: string;
  render: (data: T) => React.ReactNode;
}) {
  const [data, setData] = useState<T | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!data) return;
    const t = setTimeout(() => setData(null), AUTO_HIDE_MS);
    return () => clearTimeout(t);
  }, [data]);

  if (status === "provisioning") {
    return <Notice tone="info" title="Being prepared">Access details will appear here once our team delivers the service. You’ll get a notification.</Notice>;
  }
  if (status === "suspended") {
    return <Notice tone="warn" title="Suspended">Access is temporarily disabled. Contact support to restore it.</Notice>;
  }
  if (status !== "active") {
    return <Notice tone="neutral">This service has ended. Access details are no longer available.</Notice>;
  }
  if (!available) {
    return <Notice tone="info">Access details have not been added yet.</Notice>;
  }

  async function reveal() {
    setBusy(true);
    setError("");
    try {
      setData(await api<T>(endpoint));
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Could not load access details.");
    } finally {
      setBusy(false);
    }
  }

  return data ? (
    <div>
      <div className="divide-y divide-line">{render(data)}</div>
      <div className="mt-3 flex items-center justify-between gap-3 border-t border-line pt-3">
        <p className="text-xs text-muted">Visible only to you. Hidden again automatically after 5 minutes.</p>
        <Button size="sm" variant="secondary" onClick={() => setData(null)}>Hide</Button>
      </div>
    </div>
  ) : (
    <div className="space-y-3">
      <p className="text-[13px] text-muted">For your security, access details are hidden until you choose to view them.</p>
      <Button onClick={reveal} loading={busy}>Show access details</Button>
      <ErrorText>{error}</ErrorText>
    </div>
  );
}
