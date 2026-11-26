export type Role = "user" | "admin";

export interface User {
  id: number;
  email: string;
  full_name: string;
  phone: string | null;
  role: Role;
  is_active: boolean;
  created_at: string;
  last_login_at: string | null;
}

export interface Page<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
}

export interface Country {
  id: number;
  name: string;
  iso_code: string;
  dial_code: string;
  is_active?: boolean;
  available_count?: number;
}

export type NumberType = "mobile" | "local" | "toll_free";
export type NumberStatus = "available" | "reserved" | "assigned" | "inactive" | "retired";
export type ConnectionStatus = "not_connected" | "pending_activation" | "connected" | "suspended";

export interface PhoneNumber {
  id: number;
  number: string;
  country: Country;
  number_type: NumberType;
  sms_capable: boolean;
  voice_capable: boolean;
  price: number;
  currency: string;
  billing_period_days: number | null;
  status: NumberStatus;
  connection_status: ConnectionStatus;
}

export interface AdminNumber extends PhoneNumber {
  provider: string;
  provider_number_id: string | null;
  is_seeded: boolean;
  notes: string | null;
  owner_id: number | null;
  owner_email: string | null;
  reserved_until: string | null;
  assigned_at: string | null;
  expires_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface MyNumber {
  id: number;
  number: string;
  country: Country;
  number_type: NumberType;
  status: NumberStatus;
  connection_status: ConnectionStatus;
  sms_capable: boolean;
  voice_capable: boolean;
  can_receive_sms: boolean;
  can_receive_calls: boolean;
  assigned_at: string | null;
  expires_at: string | null;
  billing_period_days: number | null;
  order_reference: string | null;
  order_status: OrderStatus | null;
}

export type OrderStatus =
  | "pending"
  | "payment_confirmed"
  | "processing"
  | "active"
  | "completed"
  | "failed"
  | "cancelled";
export type PaymentStatus = "unpaid" | "paid" | "refunded";

export interface OrderEvent {
  status: OrderStatus;
  note: string | null;
  created_at: string;
}

export interface Order {
  reference: string;
  phone_number_id: number;
  number: string;
  country: string;
  country_iso: string | null;
  amount: number;
  currency: string;
  billing_period_days: number | null;
  status: OrderStatus;
  payment_status: PaymentStatus;
  payment_method: string;
  status_note: string | null;
  status_updated_at: string;
  reserved_until: string | null;
  paid_at: string | null;
  created_at: string;
  events: OrderEvent[];
}

export interface AdminOrder extends Order {
  id: number;
  user_id: number;
  user_email: string | null;
}

export interface Wallet {
  balance: number;
  currency: string;
  updated_at: string;
}

export interface WalletEntry {
  id: number;
  entry_type: "credit" | "debit";
  kind: "deposit" | "order_payment" | "refund" | "adjustment";
  amount: number;
  balance_after: number;
  currency: string;
  reference: string;
  description: string;
  created_at: string;
}

export type TransactionStatus = "pending" | "success" | "failed" | "abandoned";

export interface Transaction {
  reference: string;
  gateway: string;
  purpose: string;
  amount: number;
  currency: string;
  status: TransactionStatus;
  gateway_response: string | null;
  channel: string | null;
  paid_at: string | null;
  created_at: string;
}

export interface AdminTransaction extends Transaction {
  id: number;
  user_id: number;
  user_email: string | null;
  processed_at: string | null;
}

export interface PaymentConfig {
  gateway: string;
  configured: boolean;
  currency: string;
  min_deposit: number;
  max_deposit: number;
  public_key: string | null;
}

export interface Notification {
  id: number;
  kind: string;
  title: string;
  body: string;
  link: string | null;
  is_read: boolean;
  created_at: string;
}

export interface AdminUser extends User {
  wallet_balance: number;
  numbers_count: number;
  orders_count: number;
}

export interface AdminStats {
  users: number;
  numbers_total: number;
  numbers_available: number;
  numbers_assigned: number;
  orders_open: number;
  orders_total: number;
  revenue_paid: number;
  deposits_success: number;
  currency: string;
  paystack_configured: boolean;
  telecom_provider: string;
}
