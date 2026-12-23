-- QR Hak Takip - PostgreSQL 17 Initial Schema
-- Note: Also managed via Alembic (backend/alembic/versions/0001_initial_schema.py).
-- This file is mounted read-only into /docker-entrypoint-initdb.d for fresh DB bootstraps.
-- All DDL uses IF NOT EXISTS so Alembic migrations remain cleanly idempotent.

CREATE TABLE IF NOT EXISTS users (
    id UUID PRIMARY KEY,
    email VARCHAR(255) NOT NULL UNIQUE,
    full_name VARCHAR(160) NOT NULL,
    password_hash TEXT NOT NULL,
    email_verified BOOLEAN NOT NULL DEFAULT FALSE,
    otp_code_hash VARCHAR(128),
    otp_expires_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS merchants (
    id UUID PRIMARY KEY,
    name VARCHAR(160) NOT NULL,
    slug VARCHAR(120) NOT NULL UNIQUE,
    owner_user_id UUID NOT NULL REFERENCES users(id),
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS merchant_members (
    id UUID PRIMARY KEY,
    merchant_id UUID NOT NULL REFERENCES merchants(id) ON DELETE CASCADE,
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    role VARCHAR(20) NOT NULL CHECK (role IN ('OWNER', 'FULL_STAFF', 'REDEEM_ONLY')),
    status VARCHAR(20) NOT NULL DEFAULT 'ACTIVE' CHECK (status IN ('ACTIVE', 'PASSIVE', 'REVOKED')),
    device_id VARCHAR(128),
    device_label VARCHAR(120),
    revoked_at TIMESTAMPTZ,
    revoked_by_user_id UUID REFERENCES users(id),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_merchant_member UNIQUE (merchant_id, user_id)
);

CREATE INDEX IF NOT EXISTS ix_merchant_members_user ON merchant_members(user_id);

CREATE TABLE IF NOT EXISTS products (
    id UUID PRIMARY KEY,
    merchant_id UUID NOT NULL REFERENCES merchants(id) ON DELETE CASCADE,
    name VARCHAR(160) NOT NULL,
    unit VARCHAR(40) NOT NULL DEFAULT 'adet',
    unit_price_kurus INTEGER NOT NULL DEFAULT 0 CHECK (unit_price_kurus >= 0),
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_merchant_product_name UNIQUE (merchant_id, name)
);

CREATE TABLE IF NOT EXISTS customer_entitlements (
    id UUID PRIMARY KEY,
    merchant_id UUID NOT NULL REFERENCES merchants(id) ON DELETE CASCADE,
    customer_user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    product_id UUID NOT NULL REFERENCES products(id) ON DELETE CASCADE,
    balance_qty INTEGER NOT NULL DEFAULT 0 CHECK (balance_qty >= 0),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_entitlement_merchant_customer_product UNIQUE (merchant_id, customer_user_id, product_id)
);

CREATE INDEX IF NOT EXISTS ix_entitlements_customer ON customer_entitlements(customer_user_id);

CREATE TABLE IF NOT EXISTS redeem_intents (
    id UUID PRIMARY KEY,
    merchant_id UUID NOT NULL REFERENCES merchants(id) ON DELETE CASCADE,
    customer_user_id UUID NOT NULL REFERENCES users(id),
    product_id UUID NOT NULL REFERENCES products(id),
    quantity INTEGER NOT NULL CHECK (quantity > 0),
    created_by_user_id UUID NOT NULL REFERENCES users(id),
    created_by_role VARCHAR(20) NOT NULL CHECK (created_by_role IN ('OWNER', 'FULL_STAFF', 'REDEEM_ONLY')),
    created_by_device_id VARCHAR(128),
    token_nonce VARCHAR(128) NOT NULL UNIQUE,
    signature VARCHAR(128) NOT NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'PENDING' CHECK (status IN ('PENDING', 'REDEEMED', 'EXPIRED', 'CANCELLED')),
    expires_at TIMESTAMPTZ NOT NULL,
    redeemed_at TIMESTAMPTZ,
    redeemed_by_device_id VARCHAR(128),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS ix_redeem_intents_merchant_status ON redeem_intents(merchant_id, status);

CREATE TABLE IF NOT EXISTS ledger_entries (
    id UUID PRIMARY KEY,
    merchant_id UUID NOT NULL REFERENCES merchants(id),
    customer_user_id UUID NOT NULL REFERENCES users(id),
    product_id UUID NOT NULL REFERENCES products(id),
    entry_type VARCHAR(20) NOT NULL CHECK (entry_type IN ('LOAD', 'REDEEM', 'REFUND')),
    quantity_delta INTEGER NOT NULL,
    unit_price_kurus INTEGER NOT NULL DEFAULT 0 CHECK (unit_price_kurus >= 0),
    balance_after INTEGER NOT NULL CHECK (balance_after >= 0),
    actor_user_id UUID NOT NULL REFERENCES users(id),
    actor_role VARCHAR(20) NOT NULL,
    device_id VARCHAR(128),
    intent_id UUID REFERENCES redeem_intents(id),
    ref_entry_id UUID REFERENCES ledger_entries(id),
    reason TEXT,
    idempotency_key VARCHAR(128) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_ledger_merchant_idempotency UNIQUE (merchant_id, idempotency_key),
    CONSTRAINT ck_ledger_refund_requires_ref CHECK (
        entry_type <> 'REFUND' OR (ref_entry_id IS NOT NULL AND reason IS NOT NULL AND length(trim(reason)) > 0)
    )
);

CREATE INDEX IF NOT EXISTS ix_ledger_merchant_created ON ledger_entries(merchant_id, created_at);
CREATE INDEX IF NOT EXISTS ix_ledger_customer_created ON ledger_entries(customer_user_id, created_at);

-- Ensure each REDEEM entry can be refunded at most once
CREATE UNIQUE INDEX IF NOT EXISTS uq_ledger_single_refund_per_ref
    ON ledger_entries(ref_entry_id)
    WHERE entry_type = 'REFUND' AND ref_entry_id IS NOT NULL;

-- Append-only ledger immutability trigger (no UPDATE or DELETE allowed)
CREATE OR REPLACE FUNCTION prevent_ledger_mutation()
RETURNS TRIGGER AS $$
BEGIN
    RAISE EXCEPTION 'ledger_entries is append-only: % is forbidden. Create a REFUND entry instead.', TG_OP;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trg_ledger_entries_immutable ON ledger_entries;
CREATE TRIGGER trg_ledger_entries_immutable
    BEFORE UPDATE OR DELETE ON ledger_entries
    FOR EACH ROW
    EXECUTE FUNCTION prevent_ledger_mutation();
