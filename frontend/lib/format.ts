import type { ConnectionStatus, NumberStatus, NumberType, OrderStatus, PaymentStatus, TransactionStatus } from "./types";

export function money(minor: number, currency: string): string {
  const major = minor / 100;
  try {
    return new Intl.NumberFormat("en", { style: "currency", currency, currencyDisplay: "code", minimumFractionDigits: 2 })
      .format(major)
      .replace(/\u00a0/g, " ");
  } catch {
    return `${currency} ${major.toFixed(2)}`;
  }
}

export function date(value: string | null | undefined): string {
  if (!value) return "—";
  return new Date(value).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" });
}

export function dateTime(value: string | null | undefined): string {
  if (!value) return "—";
  return new Date(value).toLocaleString("en-GB", { day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" });
}

export function relative(value: string | null | undefined): string {
  if (!value) return "—";
  const diff = (Date.now() - new Date(value).getTime()) / 1000;
  const abs = Math.abs(diff);
  const fmt = new Intl.RelativeTimeFormat("en", { numeric: "auto" });
  if (abs < 60) return "just now";
  if (abs < 3600) return fmt.format(-Math.round(diff / 60), "minute");
  if (abs < 86400) return fmt.format(-Math.round(diff / 3600), "hour");
  if (abs < 86400 * 30) return fmt.format(-Math.round(diff / 86400), "day");
  return date(value);
}

/** Groups an E.164 number for readability: +254 711 204 518 */
export function prettyNumber(e164: string, dial?: string): string {
  if (dial && e164.startsWith(dial)) {
    const rest = e164.slice(dial.length);
    return `${dial} ${rest.replace(/(\d{3})(?=\d{3,})/g, "$1 ").trim()}`;
  }
  return e164;
}

export const ORDER_STATUS_LABEL: Record<OrderStatus, string> = {
  pending: "Pending",
  payment_confirmed: "Payment confirmed",
  processing: "Processing",
  active: "Active",
  completed: "Completed",
  failed: "Failed",
  cancelled: "Cancelled",
};

export const PAYMENT_STATUS_LABEL: Record<PaymentStatus, string> = { unpaid: "Unpaid", paid: "Paid", refunded: "Refunded" };

export const TX_STATUS_LABEL: Record<TransactionStatus, string> = {
  pending: "Pending",
  success: "Successful",
  failed: "Failed",
  abandoned: "Abandoned",
};

export const NUMBER_STATUS_LABEL: Record<NumberStatus, string> = {
  available: "Available",
  reserved: "Reserved",
  assigned: "Assigned",
  inactive: "Inactive",
  retired: "Retired",
};

export const CONNECTION_LABEL: Record<ConnectionStatus, string> = {
  not_connected: "Not connected",
  pending_activation: "Awaiting activation",
  connected: "Connected",
  suspended: "Suspended",
};

export const NUMBER_TYPE_LABEL: Record<NumberType, string> = { mobile: "Mobile", local: "Local", toll_free: "Toll-free" };

export function period(days: number | null): string {
  if (!days) return "one-time";
  if (days === 30) return "per month";
  if (days === 365) return "per year";
  return `per ${days} days`;
}
