import type {
  ConnectionStatus, DeliveryMethod, NumberMode, NumberStatus, NumberType, OrderStatus, OSFamily, PaymentStatus, ProductStatus,
  ProxyAuthMethod, ProxyIPType, ProxyIPVersion, ProxyProtocol, ProxyRotation, ServiceStatus, ServiceType, TransactionStatus,
} from "./types";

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

/** "$3.85 USD" — the primary, reference price. */
export function usd(minor: number): string {
  return `$${(minor / 100).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 })} USD`;
}

/** "$12.50" — a credit amount (1 credit = 1 USD). */
export function credits(minor: number): string {
  const sign = minor < 0 ? "-" : "";
  return `${sign}$${(Math.abs(minor) / 100).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
}

/** An amount in its own currency: credits for USD, "KES 1,299.00" for KES (older records). */
export function amount(minor: number, currency: string): string {
  return currency === "USD" ? credits(minor) : kes(minor);
}

/** "KES 500.00" — the settlement currency (what customers pay by M-Pesa). */
export function kes(minor: number): string {
  return `KES ${(minor / 100).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
}

/** "KES 650" — an exact M-Pesa charge (always whole shillings); keeps cents if a value ever has them. */
export function kesExact(minor: number): string {
  return minor % 100 === 0 ? `KES ${(minor / 100).toLocaleString("en-US")}` : kes(minor);
}

/** How a payment was made, for people. */
export function gatewayLabel(gateway: string): string {
  return gateway === "palpluss" ? "M-Pesa" : gateway === "paystack" ? "Paystack" : gateway;
}

/** Exchange rate as shown to people: "1 USD = KES 129.90". */
export function rateLabel(rate: number): string {
  return `1 USD = KES ${rate.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 4 })}`;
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
  cancelled: "Cancelled",
  abandoned: "Expired",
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

/** "30 days", "1 week", "3 months" — for subscription periods. */
export function duration(days: number): string {
  if (days % 365 === 0) return days === 365 ? "1 year" : `${days / 365} years`;
  if (days % 30 === 0) return days === 30 ? "30 days" : `${days / 30} months`;
  if (days === 7) return "1 week";
  return `${days} day${days === 1 ? "" : "s"}`;
}

export function gb(value: number | null, unlimited = "Unmetered"): string {
  if (value === null || value === undefined) return unlimited;
  return value >= 1000 ? `${value / 1000} TB` : `${value} GB`;
}

export const SERVICE_TYPE_LABEL: Record<ServiceType, string> = { number: "Number", proxy: "Proxy", rdp: "RDP" };

export const SERVICE_STATUS_LABEL: Record<ServiceStatus, string> = {
  provisioning: "Being prepared",
  active: "Active",
  suspended: "Suspended",
  expired: "Expired",
  cancelled: "Cancelled",
  terminated: "Terminated",
};

export const PRODUCT_STATUS_LABEL: Record<ProductStatus, string> = { active: "Listed", inactive: "Hidden", archived: "Archived" };

export const PROTOCOL_LABEL: Record<ProxyProtocol, string> = { http: "HTTP", https: "HTTPS", socks5: "SOCKS5" };
export const IP_TYPE_LABEL: Record<ProxyIPType, string> = { datacenter: "Datacenter", residential: "Residential", isp: "ISP (static residential)", mobile: "Mobile" };
export const IP_VERSION_LABEL: Record<ProxyIPVersion, string> = { ipv4: "IPv4", ipv6: "IPv6" };
/** Shown wherever an IPv6 proxy is sold or delivered. */
export const IPV6_NOTE =
  "IPv6 proxies work only on sites that support IPv6 — roughly half of them. Google search, YouTube and most webmail do not. Use IPv4 if you are unsure.";
export const AUTH_LABEL: Record<ProxyAuthMethod, string> = { user_pass: "Username & password", ip_whitelist: "IP whitelist", both: "Password or IP whitelist" };
export const ROTATION_LABEL: Record<ProxyRotation, string> = { static: "Static IP", rotating: "Rotating IP" };
export const OS_FAMILY_LABEL: Record<OSFamily, string> = { windows: "Windows", linux: "Linux" };

export const MODE_LABEL: Record<NumberMode, string> = { activation: "Activation", rental: "Rental" };
export const DELIVERY_LABEL: Record<DeliveryMethod, string> = { sms: "SMS", voice: "Voice call" };

/** "Activation · 20 min" / "Rental · 30 days" */
export function modeText(mode: NumberMode | null | undefined, days: number | null | undefined, minutes = 20): string {
  if (!mode) return "Rental";
  return mode === "activation" ? `Activation · ${minutes} min` : `Rental · ${days ?? "—"} days`;
}
