export type Role = 'OWNER' | 'FULL_STAFF' | 'REDEEM_ONLY';
export type MemberStatus = 'ACTIVE' | 'PASSIVE' | 'REVOKED';
export type EntryType = 'LOAD' | 'REDEEM' | 'REFUND';
export type ThemePref = 'system' | 'light' | 'dark';

export interface User {
  id: string;
  email: string;
  full_name: string;
  email_verified: boolean;
  created_at: string;
}

export interface Membership {
  merchant_id: string;
  merchant_name: string;
  merchant_slug: string;
  role: Role;
  status: MemberStatus;
  device_id?: string | null;
  device_label?: string | null;
}

export interface Member {
  id: string;
  merchant_id: string;
  user_id: string;
  email: string;
  full_name: string;
  role: Role;
  status: MemberStatus;
  device_id?: string | null;
  device_label?: string | null;
  revoked_at?: string | null;
  created_at: string;
}

export interface Product {
  id: string;
  merchant_id: string;
  name: string;
  unit: string;
  unit_price_kurus: number;
  is_active: boolean;
  created_at: string;
}

export interface EntitlementItem {
  id: string;
  merchant_id: string;
  merchant_name: string;
  customer_user_id: string;
  customer_email: string;
  customer_name: string;
  product_id: string;
  product_name: string;
  unit: string;
  unit_price_kurus: number;
  balance_qty: number;
  updated_at: string;
}

export interface CustomerLookupItem {
  user_id: string;
  email: string;
  full_name: string;
  balances: EntitlementItem[];
}

export interface LedgerEntry {
  id: string;
  merchant_id: string;
  merchant_name: string;
  customer_user_id: string;
  customer_email: string;
  customer_name: string;
  product_id: string;
  product_name: string;
  unit: string;
  entry_type: EntryType;
  quantity_delta: number;
  unit_price_kurus: number;
  balance_after: number;
  actor_user_id: string;
  actor_name: string;
  actor_role: string;
  device_id?: string | null;
  intent_id?: string | null;
  ref_entry_id?: string | null;
  reason?: string | null;
  idempotency_key: string;
  refunded: boolean;
  created_at: string;
}

export interface RedeemIntent {
  id: string;
  merchant_id: string;
  merchant_name: string;
  customer_user_id: string;
  customer_email: string;
  customer_name: string;
  product_id: string;
  product_name: string;
  unit: string;
  quantity: number;
  status: 'PENDING' | 'REDEEMED' | 'EXPIRED' | 'CANCELLED';
  expires_at: string;
  redeemed_at?: string | null;
  created_by_role: Role;
  created_by_device_id?: string | null;
  qr_token?: string | null;
  created_at: string;
}

export interface QrInspect {
  intent_id: string;
  merchant_id: string;
  merchant_name: string;
  product_id: string;
  product_name: string;
  unit: string;
  unit_price_kurus: number;
  quantity: number;
  current_balance_qty: number;
  balance_after_qty: number;
  expires_at: string;
  status: string;
}

export interface CustomerSummary {
  total_loaded_qty: number;
  total_redeemed_qty: number;
  total_refunded_qty: number;
  total_redeemed_kurus: number;
  total_refunded_kurus: number;
  net_spent_kurus: number;
  balances: EntitlementItem[];
  history: LedgerEntry[];
}

export interface DailyAudit {
  merchant_id: string;
  merchant_name: string;
  date: string;
  tz_offset_minutes: number;
  total_entries: number;
  total_loaded_qty: number;
  total_redeemed_qty: number;
  total_refunded_qty: number;
  entries: LedgerEntry[];
}
