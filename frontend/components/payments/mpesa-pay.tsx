"use client";

import { useEffect, useRef, useState } from "react";
import { Button, ErrorText, Field, Input, Notice } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { kesExact } from "@/lib/format";
import type { Transaction } from "@/lib/types";

/**
 * M-Pesa (STK Push through Palpluss) payment block shared by Credits, checkout and Progress.
 *
 * The browser never sees provider keys and never decides that a payment succeeded: it only asks our backend
 * to send the prompt (`start`) and then reads the status our backend verified with Palpluss.
 */

const PHONE_KEY = "voxline_mpesa_phone";
const FIRST_CHECK_MS = 5000;
const CHECK_EVERY_MS = 4000;
const GIVE_UP_MS = 3 * 60 * 1000;

/** Same rule as the backend: 07…, 01…, 2547…, +2547… (spaces and dashes ignored). */
export function validMpesaPhone(raw: string): boolean {
  return /^(?:\+?254|0)?[17]\d{8}$/.test(raw.replace(/[\s\-().]/g, ""));
}

type Stage = "idle" | "sending" | "waiting" | "slow" | "failed";

export function MpesaPay({
  amount,
  start,
  onSuccess,
  label,
  disabled,
  note,
}: {
  /** Exact KES cents that will be charged (whole shillings). */
  amount: number;
  /** Ask the backend to send the prompt; resolves with the pending transaction. */
  start: (phone: string) => Promise<Transaction>;
  /** Called once with the verified successful transaction. */
  onSuccess: (tx: Transaction) => void;
  label?: string;
  disabled?: boolean;
  note?: React.ReactNode;
}) {
  const [phone, setPhone] = useState("");
  const [stage, setStage] = useState<Stage>("idle");
  const [tx, setTx] = useState<Transaction | null>(null);
  const [error, setError] = useState("");
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const startedAt = useRef(0);
  const done = useRef(false);

  useEffect(() => {
    try {
      setPhone(localStorage.getItem(PHONE_KEY) || "");
    } catch {}
    return () => {
      if (timer.current) clearTimeout(timer.current);
    };
  }, []);

  function schedule(ref: string, ms: number) {
    if (timer.current) clearTimeout(timer.current);
    timer.current = setTimeout(() => check(ref), ms);
  }

  async function check(ref: string) {
    try {
      const t = await api<Transaction>(`/api/payments/palpluss/transactions/${encodeURIComponent(ref)}`);
      setTx(t);
      if (t.status === "success") {
        if (!done.current) {
          done.current = true;
          setStage("idle");
          onSuccess(t);
        }
        return;
      }
      if (t.status !== "pending") {
        setStage("failed");
        return;
      }
    } catch {
      // network blip: keep checking
    }
    if (Date.now() - startedAt.current > GIVE_UP_MS) {
      setStage("slow");
      return;
    }
    schedule(ref, CHECK_EVERY_MS);
  }

  async function pay() {
    setError("");
    if (!validMpesaPhone(phone)) {
      setError("Enter your M-Pesa phone number, for example 0712 345 678.");
      return;
    }
    setStage("sending");
    done.current = false;
    try {
      const t = await start(phone.trim());
      try {
        localStorage.setItem(PHONE_KEY, phone.trim());
      } catch {}
      setTx(t);
      setStage("waiting");
      startedAt.current = Date.now();
      schedule(t.reference, FIRST_CHECK_MS);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Could not send the M-Pesa prompt. Please try again.");
      setStage("idle");
    }
  }

  function reset() {
    if (timer.current) clearTimeout(timer.current);
    setStage("idle");
    setTx(null);
    setError("");
  }

  if (stage === "waiting" || stage === "slow") {
    return (
      <div className="space-y-2" aria-live="polite">
        <Notice tone={stage === "slow" ? "warn" : "info"} title={stage === "slow" ? "Still waiting for M-Pesa" : "Check your phone"}>
          {stage === "slow" ? (
            <>We haven’t had a final answer from M-Pesa yet. If you entered your PIN, it will be confirmed automatically — you can safely leave this page. Reference {tx?.reference}.</>
          ) : (
            <>
              Enter your M-Pesa PIN on <span className="font-medium tabular">{tx?.phone_masked ?? phone}</span> to pay{" "}
              <span className="font-medium tabular">{kesExact(tx?.amount ?? amount)}</span>. This page updates by itself.
            </>
          )}
        </Notice>
        {stage === "waiting" && (
          <p className="flex items-center gap-2 text-xs text-muted">
            <span className="inline-block h-3 w-3 animate-spin rounded-full border-2 border-line-strong border-t-accent" aria-hidden />
            Waiting for M-Pesa to confirm…
          </p>
        )}
        <div className="flex flex-wrap gap-2">
          {stage === "slow" && tx && (
            <Button size="sm" variant="secondary" onClick={() => { startedAt.current = Date.now(); setStage("waiting"); check(tx.reference); }}>
              Check again
            </Button>
          )}
          <Button size="sm" variant="ghost" onClick={reset}>No prompt? Send a new one</Button>
        </div>
      </div>
    );
  }

  return (
    <div className="space-y-2.5">
      {stage === "failed" && tx && (
        <Notice tone="bad" title={tx.status === "cancelled" ? "Payment cancelled" : tx.status === "abandoned" ? "Payment expired" : "Payment failed"}>
          {tx.gateway_response || "M-Pesa didn’t complete the payment."} Nothing was charged to your credits. You can try again.
        </Notice>
      )}
      <Field label="M-Pesa phone number" hint="You’ll get a prompt on this phone to enter your M-Pesa PIN.">
        <Input
          type="tel"
          inputMode="tel"
          autoComplete="tel"
          placeholder="0712 345 678"
          value={phone}
          onChange={(e) => setPhone(e.target.value)}
          onKeyDown={(e) => { if (e.key === "Enter") pay(); }}
          disabled={stage === "sending" || disabled}
          aria-label="M-Pesa phone number"
        />
      </Field>
      <ErrorText>{error}</ErrorText>
      <Button className="w-full" loading={stage === "sending"} disabled={disabled} onClick={pay}>
        {label ?? `Pay ${kesExact(amount)} with M-Pesa`}
      </Button>
      {note && <p className="text-xs leading-relaxed text-muted">{note}</p>}
    </div>
  );
}
