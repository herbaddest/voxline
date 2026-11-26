import type { Order, ServiceType } from "./types";

export const SERVICE_PATH: Record<ServiceType, string> = { number: "numbers", proxy: "proxies", rdp: "rdps" };
export const SERVICE_NOUN: Record<ServiceType, string> = { number: "number", proxy: "proxy", rdp: "RDP server" };

/** Link to the purchased service in My Services, or null when the order never produced one. */
export function serviceHref(o: Pick<Order, "service_type" | "service_id">): string | null {
  return o.service_id ? `/my-services/${SERVICE_PATH[o.service_type]}/${o.service_id}` : null;
}

/** Order item labels: phone numbers in monospace, product names in the normal face. */
export function labelClass(type: ServiceType): string {
  return type === "number" ? "font-mono tabular" : "";
}
