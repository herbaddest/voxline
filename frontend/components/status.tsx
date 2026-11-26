import { Badge, cx } from "./ui";
import {
  CONNECTION_LABEL,
  PRODUCT_STATUS_LABEL,
  SERVICE_STATUS_LABEL,
  SERVICE_TYPE_LABEL,
  NUMBER_STATUS_LABEL,
  ORDER_STATUS_LABEL,
  PAYMENT_STATUS_LABEL,
  TX_STATUS_LABEL,
  dateTime,
} from "@/lib/format";
import type {
  ConnectionStatus, NumberStatus, OrderEvent, OrderStatus, PaymentStatus, ProductStatus, ServiceStatus, ServiceType, TransactionStatus,
} from "@/lib/types";

const orderTone: Record<OrderStatus, "neutral" | "ok" | "warn" | "bad" | "info" | "accent"> = {
  pending: "warn",
  payment_confirmed: "info",
  processing: "info",
  active: "ok",
  completed: "neutral",
  failed: "bad",
  cancelled: "neutral",
};

export function OrderStatusBadge({ status }: { status: OrderStatus }) {
  return <Badge tone={orderTone[status]}>{ORDER_STATUS_LABEL[status]}</Badge>;
}

export function PaymentStatusBadge({ status }: { status: PaymentStatus }) {
  return <Badge tone={status === "paid" ? "ok" : status === "refunded" ? "info" : "warn"}>{PAYMENT_STATUS_LABEL[status]}</Badge>;
}

export function TxStatusBadge({ status }: { status: TransactionStatus }) {
  const tone = status === "success" ? "ok" : status === "pending" ? "warn" : status === "failed" ? "bad" : "neutral";
  return <Badge tone={tone}>{TX_STATUS_LABEL[status]}</Badge>;
}

export function NumberStatusBadge({ status }: { status: NumberStatus }) {
  const tone = status === "available" ? "ok" : status === "reserved" ? "warn" : status === "assigned" ? "accent" : "neutral";
  return <Badge tone={tone}>{NUMBER_STATUS_LABEL[status]}</Badge>;
}

export function ConnectionBadge({ status }: { status: ConnectionStatus }) {
  const tone = status === "connected" ? "ok" : status === "pending_activation" ? "warn" : status === "suspended" ? "bad" : "neutral";
  return <Badge tone={tone}>{CONNECTION_LABEL[status]}</Badge>;
}

export function ServiceTypeBadge({ type }: { type: ServiceType }) {
  return (
    <span className="inline-flex items-center rounded-sm border border-line-strong bg-panel px-1.5 py-px text-[11px] font-medium tracking-wide text-ink uppercase">
      {SERVICE_TYPE_LABEL[type]}
    </span>
  );
}

export function ServiceStatusBadge({ status }: { status: ServiceStatus }) {
  const tone = status === "active" ? "ok" : status === "provisioning" ? "info" : status === "suspended" ? "warn" : status === "terminated" ? "bad" : "neutral";
  return <Badge tone={tone}>{SERVICE_STATUS_LABEL[status]}</Badge>;
}

export function ProductStatusBadge({ status }: { status: ProductStatus }) {
  return <Badge tone={status === "active" ? "ok" : "neutral"}>{PRODUCT_STATUS_LABEL[status]}</Badge>;
}

/* ------------------------------------------------------------------ progress */
const STEPS: OrderStatus[] = ["pending", "payment_confirmed", "processing", "active", "completed"];

export function ProgressSteps({ status, compact = false }: { status: OrderStatus; compact?: boolean }) {
  const halted = status === "failed" || status === "cancelled";
  const idx = STEPS.indexOf(status);
  return (
    <div>
      <div className="flex items-center gap-1" aria-label={`Progress: ${ORDER_STATUS_LABEL[status]}`}>
        {STEPS.map((s, i) => {
          const done = !halted && i <= idx;
          return (
            <div
              key={s}
              title={ORDER_STATUS_LABEL[s]}
              className={cx("h-1.5 flex-1 rounded-full", done ? "bg-accent" : halted ? "bg-[#ece6e4]" : "bg-line")}
            />
          );
        })}
      </div>
      {!compact && (
        <div className="mt-2 hidden grid-cols-5 gap-1 text-[11px] text-muted sm:grid">
          {STEPS.map((s, i) => (
            <span key={s} className={cx(!halted && i === idx && "font-medium text-ink")}>
              {ORDER_STATUS_LABEL[s]}
            </span>
          ))}
        </div>
      )}
    </div>
  );
}

export function Timeline({ events }: { events: OrderEvent[] }) {
  const list = [...events].reverse();
  return (
    <ol className="relative">
      {list.map((e, i) => (
        <li key={i} className="relative flex gap-3 pb-5 last:pb-0">
          {i < list.length - 1 && <span className="absolute top-3 left-[5px] h-full w-px bg-line" />}
          <span className={cx("relative mt-1.5 h-[11px] w-[11px] shrink-0 rounded-full border-2", i === 0 ? "border-accent bg-accent" : "border-line-strong bg-panel")} />
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-sm font-medium">{ORDER_STATUS_LABEL[e.status]}</span>
              <span className="text-xs text-muted">{dateTime(e.created_at)}</span>
            </div>
            {e.note && <p className="mt-0.5 text-[13px] text-muted">{e.note}</p>}
          </div>
        </li>
      ))}
    </ol>
  );
}
