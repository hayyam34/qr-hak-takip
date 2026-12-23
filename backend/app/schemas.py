import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field

RoleType = Literal["OWNER", "FULL_STAFF", "REDEEM_ONLY"]
MemberStatusType = Literal["ACTIVE", "PASSIVE", "REVOKED"]
EntryType = Literal["LOAD", "REDEEM", "REFUND"]


# --- Auth ---
class RegisterRequest(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=160)
    password: str = Field(min_length=8, max_length=128)


class RegisterResponse(BaseModel):
    user_id: uuid.UUID
    email: EmailStr
    email_verified: bool
    message: str
    dev_otp_hint: str | None = None


class VerifyEmailRequest(BaseModel):
    email: EmailStr
    otp_code: str = Field(min_length=6, max_length=6)


class ResendOtpRequest(BaseModel):
    email: EmailStr


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class MembershipSummary(BaseModel):
    merchant_id: uuid.UUID
    merchant_name: str
    merchant_slug: str
    role: RoleType
    status: MemberStatusType
    device_id: str | None = None
    device_label: str | None = None


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: EmailStr
    full_name: str
    email_verified: bool
    created_at: datetime


class AuthTokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserResponse
    memberships: list[MembershipSummary] = []


class MeResponse(BaseModel):
    user: UserResponse
    memberships: list[MembershipSummary] = []


# --- Merchants & Members ---
class MerchantCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    slug: str | None = Field(default=None, min_length=2, max_length=120)
    device_id: str | None = Field(default=None, max_length=128)
    device_label: str | None = Field(default=None, max_length=120)


class MerchantResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    slug: str
    owner_user_id: uuid.UUID
    is_active: bool
    created_at: datetime


class MemberUpsertRequest(BaseModel):
    email: EmailStr
    role: RoleType
    status: Literal["ACTIVE", "PASSIVE"] = "ACTIVE"
    device_id: str | None = Field(default=None, max_length=128)
    device_label: str | None = Field(default=None, max_length=120)


class MemberUpdateRequest(BaseModel):
    role: RoleType | None = None
    status: Literal["ACTIVE", "PASSIVE", "REVOKED"] | None = None
    device_id: str | None = Field(default=None, max_length=128)
    device_label: str | None = Field(default=None, max_length=120)


class MemberResponse(BaseModel):
    id: uuid.UUID
    merchant_id: uuid.UUID
    user_id: uuid.UUID
    email: EmailStr
    full_name: str
    role: RoleType
    status: MemberStatusType
    device_id: str | None = None
    device_label: str | None = None
    revoked_at: datetime | None = None
    created_at: datetime


class CustomerLookupItem(BaseModel):
    user_id: uuid.UUID
    email: EmailStr
    full_name: str
    balances: list["EntitlementItem"] = []


# --- Products ---
class ProductCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    unit: str = Field(default="adet", min_length=1, max_length=40)
    unit_price_kurus: int = Field(default=0, ge=0)


class ProductUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=160)
    unit: str | None = Field(default=None, min_length=1, max_length=40)
    unit_price_kurus: int | None = Field(default=None, ge=0)
    is_active: bool | None = None


class ProductResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    merchant_id: uuid.UUID
    name: str
    unit: str
    unit_price_kurus: int
    is_active: bool
    created_at: datetime


# --- Entitlements & Ledger ---
class EntitlementLoadRequest(BaseModel):
    customer_user_id: uuid.UUID | None = None
    customer_email: EmailStr | None = None
    product_id: uuid.UUID
    quantity: int = Field(gt=0, le=100000)
    idempotency_key: str | None = Field(default=None, min_length=4, max_length=128)
    note: str | None = Field(default=None, max_length=300)


class EntitlementItem(BaseModel):
    id: uuid.UUID
    merchant_id: uuid.UUID
    merchant_name: str
    customer_user_id: uuid.UUID
    customer_email: EmailStr
    customer_name: str
    product_id: uuid.UUID
    product_name: str
    unit: str
    unit_price_kurus: int
    balance_qty: int
    updated_at: datetime


class LedgerEntryResponse(BaseModel):
    id: uuid.UUID
    merchant_id: uuid.UUID
    merchant_name: str
    customer_user_id: uuid.UUID
    customer_email: EmailStr
    customer_name: str
    product_id: uuid.UUID
    product_name: str
    unit: str
    entry_type: EntryType
    quantity_delta: int
    unit_price_kurus: int
    balance_after: int
    actor_user_id: uuid.UUID
    actor_name: str
    actor_role: str
    device_id: str | None = None
    intent_id: uuid.UUID | None = None
    ref_entry_id: uuid.UUID | None = None
    reason: str | None = None
    idempotency_key: str
    refunded: bool = False
    created_at: datetime


# --- Reverse QR ---
class RedeemIntentCreateRequest(BaseModel):
    customer_user_id: uuid.UUID | None = None
    customer_email: EmailStr | None = None
    product_id: uuid.UUID
    quantity: int = Field(gt=0, le=10000)


class RedeemIntentResponse(BaseModel):
    id: uuid.UUID
    merchant_id: uuid.UUID
    merchant_name: str
    customer_user_id: uuid.UUID
    customer_email: EmailStr
    customer_name: str
    product_id: uuid.UUID
    product_name: str
    unit: str
    quantity: int
    status: Literal["PENDING", "REDEEMED", "EXPIRED", "CANCELLED"]
    expires_at: datetime
    redeemed_at: datetime | None = None
    created_by_role: RoleType
    created_by_device_id: str | None = None
    qr_token: str | None = None
    created_at: datetime


class QrTokenRequest(BaseModel):
    qr_token: str = Field(min_length=10, max_length=2048)


class QrConfirmRequest(BaseModel):
    qr_token: str = Field(min_length=10, max_length=2048)
    idempotency_key: str | None = Field(default=None, min_length=4, max_length=128)


class QrInspectResponse(BaseModel):
    intent_id: uuid.UUID
    merchant_id: uuid.UUID
    merchant_name: str
    product_id: uuid.UUID
    product_name: str
    unit: str
    unit_price_kurus: int
    quantity: int
    current_balance_qty: int
    balance_after_qty: int
    expires_at: datetime
    status: str


# --- Refunds ---
class RefundRequest(BaseModel):
    ref_entry_id: uuid.UUID
    reason: str = Field(min_length=3, max_length=500)
    idempotency_key: str | None = Field(default=None, min_length=4, max_length=128)


# --- Reports ---
class ReportEmailRequest(BaseModel):
    start_date: str | None = None
    end_date: str | None = None
    tz_offset_minutes: int | None = Field(default=None, ge=-720, le=840)


class ReportEmailResponse(BaseModel):
    sent: bool
    recipient: EmailStr
    message: str


class CustomerProductSpendingItem(BaseModel):
    merchant_name: str
    product_name: str
    unit: str
    loaded_qty: int
    loaded_kurus: int
    redeemed_qty: int
    redeemed_kurus: int
    refunded_qty: int
    refunded_kurus: int
    net_spent_kurus: int


class CustomerSummaryResponse(BaseModel):
    start_date: str | None = None
    end_date: str | None = None
    total_loaded_qty: int
    total_loaded_kurus: int = 0
    total_redeemed_qty: int
    total_refunded_qty: int
    total_redeemed_kurus: int
    total_refunded_kurus: int
    net_spent_kurus: int
    balances: list[EntitlementItem]
    spending_by_item: list[CustomerProductSpendingItem] = []
    history: list[LedgerEntryResponse]


class DailyAuditResponse(BaseModel):
    merchant_id: uuid.UUID
    merchant_name: str
    date: str
    tz_offset_minutes: int
    total_entries: int
    total_loaded_qty: int
    total_redeemed_qty: int
    total_refunded_qty: int
    entries: list[LedgerEntryResponse]


class MerchantCustomerBalanceMini(BaseModel):
    product_name: str
    unit: str
    balance_qty: int
    unit_price_kurus: int


class MerchantCustomerSummary(BaseModel):
    customer_user_id: uuid.UUID
    customer_name: str
    customer_email: EmailStr
    loaded_qty: int
    loaded_kurus: int
    redeemed_qty: int
    redeemed_kurus: int
    refunded_qty: int
    refunded_kurus: int
    net_redeemed_kurus: int
    remaining_balances: list[MerchantCustomerBalanceMini] = []


class MerchantActorSummary(BaseModel):
    actor_user_id: uuid.UUID
    actor_name: str
    actor_role: str
    total_actions: int
    load_count: int
    redeem_count: int
    refund_count: int
    total_loaded_kurus: int
    total_redeemed_kurus: int


class MerchantReportResponse(BaseModel):
    merchant_id: uuid.UUID
    merchant_name: str
    start_date: str
    end_date: str
    tz_offset_minutes: int
    total_entries: int
    total_loaded_qty: int
    total_redeemed_qty: int
    total_refunded_qty: int
    total_loaded_kurus: int
    total_redeemed_kurus: int
    total_refunded_kurus: int
    net_redeemed_kurus: int
    customer_earnings: list[MerchantCustomerSummary]
    actor_summary: list[MerchantActorSummary]
    remaining_entitlements: list[EntitlementItem]
    entries: list[LedgerEntryResponse]


CustomerLookupItem.model_rebuild()
