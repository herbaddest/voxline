"use client";

import { useState, type InputHTMLAttributes } from "react";
import { PASSWORD_RULES } from "@/lib/password";
import { cx } from "./ui";

const field =
  "w-full h-9 rounded border border-line-strong bg-panel pl-3 pr-10 text-sm text-ink placeholder:text-muted/70 focus:border-accent focus:outline-none disabled:bg-subtle";

function EyeIcon({ off }: { off: boolean }) {
  return (
    <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12Z" />
      <circle cx="12" cy="12" r="3" />
      {off && <path d="M3 3l18 18" />}
    </svg>
  );
}

/** Password field with an eye button that shows or hides what is typed. */
export function PasswordInput({ className, ...props }: Omit<InputHTMLAttributes<HTMLInputElement>, "type">) {
  const [shown, setShown] = useState(false);
  return (
    <div className="relative">
      <input {...props} type={shown ? "text" : "password"} className={cx(field, className)} />
      <button
        type="button"
        onClick={() => setShown((s) => !s)}
        aria-label={shown ? "Hide password" : "Show password"}
        aria-pressed={shown}
        title={shown ? "Hide password" : "Show password"}
        className="absolute inset-y-0 right-0 flex w-10 items-center justify-center rounded-r text-muted hover:text-ink focus-visible:text-ink focus-visible:outline-none"
      >
        <EyeIcon off={shown} />
      </button>
    </div>
  );
}

/** Live checklist under a new-password field; each rule turns green once it is met. */
export function PasswordChecklist({ password }: { password: string }) {
  return (
    <ul className="mt-2 grid max-w-md grid-cols-2 gap-x-3 gap-y-1 text-xs" aria-label="Password rules">
      {PASSWORD_RULES.map((r) => {
        const ok = r.test(password);
        return (
          <li key={r.label} className={cx("flex items-center gap-1.5", ok ? "text-ok" : "text-muted")}>
            <span aria-hidden="true" className={cx("inline-flex h-3.5 w-3.5 shrink-0 items-center justify-center rounded-full border text-[9px] leading-none", ok ? "border-ok bg-ok text-white" : "border-line-strong")}>
              {ok ? "✓" : ""}
            </span>
            {r.label}
            <span className="sr-only">{ok ? "(done)" : "(missing)"}</span>
          </li>
        );
      })}
    </ul>
  );
}
