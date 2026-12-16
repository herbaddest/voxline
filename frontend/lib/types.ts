export type Role = "user" | "admin";

/** Catalogue prices are stored in USD or KES; customers are always charged in KES. */
export type PriceCurrency = "USD" | "KES";

export interface Quote {
  service_type: ServiceType;
  item_id: number | null;
  list_price: number;
  list_currency: PriceCurrency;
  price_usd: number;
  price_kes: number;
  fee_amount: number;
  fee_percent: number;
  fee_fixed: number;
  total: number;
  currency: string;
  fx_rate: number;
  rate_updated_at: string | null;
  mpesa_fee: number; // paying this item directly by M-Pesa (KES cents)
  mpesa_rounding: number;
  mpesa_total: number;
}

export interface Pricing {
  base: "USD";
  quote: string;
  usd_kes_rate: number;
  fee_percent: number;
  fee_fixed: number;
  updated_at: string | null;
  source: "admin" | "config";
}

export interface PricingRate {
  id: number;
  usd_kes_rate: number;
  fee_percent: number;
  fee_fixed: number;
  note: string | null;
  source: string;
  created_by_email: string | null;
  created_at: string;
}

export interface User {
  id: number;
  email: string;
  full_name: string;
  phone: string | null;
  role: Role;
  is_active: boolean;
  created_at: string;
  last_login_at: string | null;
  /** False for accounts created with Google that have not set a password yet. */
  has_password?: boolean;
  google_linked?: boolean;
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
  price: number | null;          // legacy per-line price; numbers are priced per service now
  currency: PriceCurrency | null;
  price_usd: number;
  price_kes: number;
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
  paid_usd: number | null;
  paid_amount: number | null;
  paid_currency: string | null;
  number_service: string | null;
  number_service_general: boolean | null;
  number_mode: NumberMode | null;
  delivery_method: DeliveryMethod | null;
  activation_expires_at: string | null;
  code_received: boolean;
  can_cancel: boolean;
  telecom_connected: boolean;
}

/* ------------------------------------------------------------------ number services */
export type NumberMode = "activation" | "rental";
export type DeliveryMethod = "sms" | "voice";

export interface Money {
  price: number;
  currency: PriceCurrency;
  price_usd: number;
  price_kes: number;
}

export interface NumberServiceSummary {
  slug: string;
  name: string;
  is_general: boolean;
  description: string | null;
  from_price: Money | null;
  countries_in_stock: number;
}

export interface CountryOffer {
  country: Country;
  activation: Money | null;
  rental_7d: Money | null;
  rental_30d: Money | null;
  sms_stock: number;
  voice_stock: number;
}

export interface NumberServiceDetail extends NumberServiceSummary {
  activation_minutes: number;
  rental_terms: number[];
  telecom_connected: boolean;
  countries: CountryOffer[];
}

export interface PriceRow {
  id: number;
  country: Country | null;
  currency: "USD";
  activation_price: number | null;
  rental_7d_price: number | null;
  rental_30d_price: number | null;
  is_active: boolean;
}

export interface AdminNumberService {
  id: number;
  slug: string;
  name: string;
  is_general: boolean;
  description: string | null;
  match_keywords: string | null;
  is_active: boolean;
  sort_order: number;
  is_seeded: boolean;
  orders_count: number;
  min_price_usd: string;
  default: PriceRow | null;
  overrides: PriceRow[];
  created_at: string;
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

export type ServiceType = "number" | "proxy" | "rdp";

export interface Order {
  reference: string;
  service_type: ServiceType;
  item_label: string;
  item_detail: string | null;
  item_id: number | null;
  service_id: number | null;
  country: string;
  country_iso: string | null;
  amount: number;            // total charged (KES)
  currency: string;
  list_price: number;
  list_currency: PriceCurrency;
  price_usd: number;
  price_kes: number;
  fee_amount: number;
  fx_rate: number;
  billing_period_days: number | null;
  number_service_name: string | null;
  number_service_slug: string | null;
  number_mode: NumberMode | null;
  delivery_method: DeliveryMethod | null;
  assigned_number: string | null;     // shown once paid
  activated_at: string | null;
  activation_expires_at: string | null;
  status: OrderStatus;
  payment_status: PaymentStatus;
  payment_method: string;
  status_note: string | null;
  status_updated_at: string;
  reserved_until: string | null;
  paid_at: string | null;
  created_at: string;
  events: OrderEvent[];
  mpesa_total?: number | null; // unpaid order: exact KES cents to pay it by M-Pesa
}

export interface AdminOrder extends Order {
  id: number;
  user_id: number;
  user_email: string | null;
  delivery_set: boolean | null;
  service_status: ServiceStatus | null;
  allowed_ips: string[] | null;
  delivery_note: string | null;
}

/* ------------------------------------------------------------------ proxies & RDPs */
export type ProductStatus = "active" | "inactive" | "archived";
export type ServiceStatus = "provisioning" | "active" | "suspended" | "expired" | "cancelled" | "terminated";
export type ProxyProtocol = "http" | "https" | "socks5";
export type ProxyIPType = "datacenter" | "residential" | "isp" | "mobile";
export type ProxyIPVersion = "ipv4" | "ipv6";
export type ProxyAuthMethod = "user_pass" | "ip_whitelist" | "both";
export type ProxyRotation = "static" | "rotating";
export type OSFamily = "windows" | "linux";

interface ProductBase {
  id: number;
  name: string;
  country: Country;
  duration_days: number;
  price: number;
  currency: PriceCurrency;
  price_usd: number;
  price_kes: number;
  in_stock: boolean;
  stock_label: string;
  description: string | null;
  bandwidth_gb: number | null;
}

interface AdminProductFields {
  stock: number | null;
  status: ProductStatus;
  provider: string;
  is_seeded: boolean;
  notes: string | null;
  created_at: string;
  updated_at: string;
}

export interface ProxyProduct extends ProductBase {
  city: string | null;
  protocol: ProxyProtocol;
  ip_type: ProxyIPType;
  ip_version: ProxyIPVersion;
  auth_method: ProxyAuthMethod;
  rotation: ProxyRotation;
}
export interface AdminProxyProduct extends ProxyProduct, AdminProductFields {
  provider_product_id: string | null;
}

export interface RDPPlan extends ProductBase {
  location: string | null;
  os_family: OSFamily;
  os_name: string;
  cpu_cores: number;
  ram_gb: number;
  storage_gb: number;
  storage_type: string;
  admin_access: boolean;
}
export interface AdminRDPPlan extends RDPPlan, AdminProductFields {
  provider_plan_id: string | null;
}

interface MyServiceBase {
  id: number;
  order_reference: string | null;
  paid_usd: number | null;
  paid_amount: number | null;
  paid_currency: string | null;
  country_name: string;
  country_iso: string;
  bandwidth_gb: number | null;
  duration_days: number;
  service_status: ServiceStatus;
  credentials_available: boolean;
  delivery_note: string | null;
  activated_at: string | null;
  expires_at: string | null;
  created_at: string;
}

export interface MyProxy extends MyServiceBase {
  product_name: string;
  city: string | null;
  protocol: ProxyProtocol;
  ip_type: ProxyIPType;
  ip_version: ProxyIPVersion;
  auth_method: ProxyAuthMethod;
  rotation: ProxyRotation;
  allowed_ips: string[] | null;
}

export interface MyRDP extends MyServiceBase {
  plan_name: string;
  location: string | null;
  os_family: OSFamily;
  os_name: string;
  cpu_cores: number;
  ram_gb: number;
  storage_gb: number;
  storage_type: string;
  admin_access: boolean;
}

export interface ProxyCredentials {
  host: string;
  port: number;
  username: string | null;
  password: string | null;
  protocol: ProxyProtocol;
  connection_string: string;
}

export interface RDPCredentials {
  host: string;
  port: number;
  username: string;
  password: string;
}

/** Credits: 1 credit = 1 US dollar, amounts in USD cents. */
export interface Wallet {
  balance: number;
  currency: string;
  balance_kes: number;
  updated_at: string;
}

export interface CreditPack {
  id: number;
  credits: number;
  label: string | null;
  price_kes: number;
  fee_amount: number;
  rounding: number; // KES cents added to reach a whole shilling (M-Pesa)
  total: number; // exact KES cents charged by M-Pesa
  fx_rate: number;
}

export interface AdminCreditPack {
  id: number;
  credits: number;
  label: string | null;
  is_active: boolean;
  sort_order: number;
  created_at: string;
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

export type TransactionStatus = "pending" | "success" | "failed" | "cancelled" | "abandoned";

/** A payment attempt: M-Pesa through Palpluss (older rows: Paystack). Amounts in KES cents. */
export interface Transaction {
  reference: string;
  gateway: string;
  purpose: "wallet_deposit" | "order_payment";
  amount: number;
  currency: string;
  amount_usd: number | null;
  fee_amount: number;
  fx_rate: number | null;
  order_reference: string | null;
  status: TransactionStatus;
  provider_status: string | null;
  gateway_response: string | null;
  channel: string | null;
  phone_masked: string | null;
  mpesa_receipt: string | null;
  amount_paid: number | null;
  livemode: boolean | null;
  paid_at: string | null;
  created_at: string;
}

export interface AdminTransaction extends Transaction {
  id: number;
  user_id: number;
  user_email: string | null;
  user_name: string | null;
  phone: string | null;
  gateway_transaction_id: string | null;
  provider_checkout_id: string | null;
  result_code: string | null;
  processed_at: string | null;
}

export interface PaymentConfig {
  gateway: string;
  method: string;
  configured: boolean;
  currency: string;
  credit_currency: string;
  max_amount: number;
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
  proxies_count: number;
  rdps_count: number;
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
  credits_sold: number;
  credits_outstanding: number;
  currency: string;
  payments_configured: boolean;
  telecom_provider: string;
  proxy_products_active: number;
  rdp_plans_active: number;
  proxies_active: number;
  rdps_active: number;
  deliveries_pending: number;
  proxy_provider: string;
  rdp_provider: string;
}
