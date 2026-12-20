-- Phase 5 real financial platform. Existing simulated balances/tables remain
-- isolated and are never converted into real paid balances.

ALTER TABLE deployments ADD COLUMN funding_mode TEXT NOT NULL DEFAULT 'SIMULATED'
    CHECK (funding_mode IN ('SIMULATED', 'REAL'));

CREATE TABLE billing_profiles (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    account_type TEXT NOT NULL CHECK (account_type IN ('INDIVIDUAL', 'BUSINESS')),
    full_name TEXT NOT NULL,
    legal_company_name TEXT,
    billing_email TEXT NOT NULL,
    country_code TEXT NOT NULL CHECK (length(country_code) = 2 AND country_code = upper(country_code)),
    region TEXT NOT NULL DEFAULT '',
    city TEXT NOT NULL,
    postal_code TEXT NOT NULL,
    address_line1 TEXT NOT NULL,
    address_line2 TEXT NOT NULL DEFAULT '',
    tax_id TEXT,
    vat_id TEXT,
    trade_registry_number TEXT,
    is_default INTEGER NOT NULL DEFAULT 0 CHECK (is_default IN (0, 1)),
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL
);

CREATE INDEX idx_billing_profiles_user ON billing_profiles(user_id, updated_at DESC);
CREATE UNIQUE INDEX idx_billing_profiles_one_default
ON billing_profiles(user_id) WHERE is_default = 1;

CREATE TABLE bnr_exchange_rates (
    id TEXT PRIMARY KEY,
    currency TEXT NOT NULL CHECK (currency = 'USD'),
    publication_date TEXT NOT NULL,
    rate_ron_per_usd TEXT NOT NULL,
    rate_units INTEGER NOT NULL CHECK (rate_units > 0),
    source_url TEXT NOT NULL,
    retrieved_at REAL NOT NULL,
    response_sha256 TEXT NOT NULL CHECK (length(response_sha256) = 64)
);

CREATE INDEX idx_bnr_exchange_rates_latest
ON bnr_exchange_rates(currency, publication_date DESC, retrieved_at DESC);

CREATE TABLE tax_policies (
    id TEXT PRIMARY KEY,
    version INTEGER NOT NULL CHECK (version >= 1),
    country_code TEXT NOT NULL CHECK (length(country_code) = 2),
    customer_type TEXT NOT NULL CHECK (customer_type IN ('INDIVIDUAL', 'BUSINESS', 'ANY')),
    vat_registered TEXT NOT NULL CHECK (vat_registered IN ('YES', 'NO', 'ANY')),
    treatment TEXT NOT NULL,
    rate_basis_points INTEGER NOT NULL CHECK (rate_basis_points BETWEEN 0 AND 10000),
    tax_inclusive INTEGER NOT NULL DEFAULT 0 CHECK (tax_inclusive IN (0, 1)),
    reverse_charge INTEGER NOT NULL DEFAULT 0 CHECK (reverse_charge IN (0, 1)),
    invoice_note TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL CHECK (status IN ('DRAFT', 'APPROVED', 'RETIRED')),
    approved_by TEXT,
    approved_at REAL,
    evidence_ref TEXT NOT NULL DEFAULT '',
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL,
    UNIQUE(country_code, customer_type, vat_registered, version)
);

CREATE INDEX idx_tax_policies_active
ON tax_policies(country_code, customer_type, vat_registered, status, version DESC);

INSERT INTO tax_policies(
    id, version, country_code, customer_type, vat_registered, treatment,
    rate_basis_points, tax_inclusive, reverse_charge, invoice_note, status,
    approved_by, approved_at, evidence_ref, created_at, updated_at
) VALUES (
    'ro-draft-accountant-review', 1, 'RO', 'ANY', 'ANY',
    'PENDING_ACCOUNTANT_REVIEW', 0, 0, 0,
    'Not approved for invoicing or live checkout.', 'DRAFT',
    NULL, NULL, 'docs/TAX_AND_EFACTURA_REVIEW.md',
    strftime('%s','now'), strftime('%s','now')
);

CREATE TABLE payment_orders (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id),
    billing_profile_id TEXT NOT NULL REFERENCES billing_profiles(id),
    idempotency_key TEXT NOT NULL,
    merchant_reference TEXT NOT NULL UNIQUE,
    requested_credit_minor INTEGER NOT NULL CHECK (requested_credit_minor > 0),
    credit_amount_units INTEGER NOT NULL CHECK (credit_amount_units > 0),
    checkout_currency TEXT NOT NULL CHECK (checkout_currency IN ('RON', 'USD')),
    checkout_subtotal_minor INTEGER NOT NULL CHECK (checkout_subtotal_minor > 0),
    checkout_tax_minor INTEGER NOT NULL DEFAULT 0 CHECK (checkout_tax_minor >= 0),
    checkout_total_minor INTEGER NOT NULL CHECK (checkout_total_minor > 0),
    tax_policy_id TEXT NOT NULL REFERENCES tax_policies(id),
    tax_treatment TEXT NOT NULL,
    tax_rate_basis_points INTEGER NOT NULL CHECK (tax_rate_basis_points BETWEEN 0 AND 10000),
    tax_inclusive INTEGER NOT NULL DEFAULT 0 CHECK (tax_inclusive IN (0, 1)),
    reverse_charge INTEGER NOT NULL DEFAULT 0 CHECK (reverse_charge IN (0, 1)),
    fx_rate_units INTEGER,
    fx_rate_decimal TEXT,
    fx_publication_date TEXT,
    fx_retrieved_at REAL,
    fx_source_url TEXT,
    quote_expires_at REAL NOT NULL,
    billing_snapshot_json TEXT NOT NULL,
    terms_version TEXT NOT NULL,
    terms_accepted_at REAL NOT NULL,
    privacy_version TEXT NOT NULL,
    privacy_acknowledged_at REAL NOT NULL,
    provider TEXT NOT NULL DEFAULT 'revolut' CHECK (provider = 'revolut'),
    provider_order_id TEXT UNIQUE,
    provider_checkout_url TEXT,
    provider_state TEXT NOT NULL DEFAULT 'CREATING',
    status TEXT NOT NULL DEFAULT 'CREATING'
        CHECK (status IN (
            'CREATING', 'PENDING', 'COMPLETED', 'FAILED', 'CANCELLED',
            'EXPIRED', 'REFUNDED', 'PARTIALLY_REFUNDED', 'DISPUTED',
            'CHARGEBACK'
        )),
    failure_reason TEXT,
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL,
    completed_at REAL,
    UNIQUE(user_id, idempotency_key)
);

CREATE INDEX idx_payment_orders_user_time
ON payment_orders(user_id, created_at DESC);
CREATE INDEX idx_payment_orders_status
ON payment_orders(status, updated_at);

CREATE TRIGGER payment_orders_quote_immutable
BEFORE UPDATE OF user_id, billing_profile_id, merchant_reference,
    requested_credit_minor, credit_amount_units, checkout_currency,
    checkout_subtotal_minor, checkout_tax_minor, checkout_total_minor,
    tax_policy_id, tax_treatment, tax_rate_basis_points, tax_inclusive,
    reverse_charge, fx_rate_units, fx_rate_decimal, fx_publication_date,
    fx_retrieved_at, fx_source_url, quote_expires_at, billing_snapshot_json,
    terms_version, terms_accepted_at, privacy_version, privacy_acknowledged_at
ON payment_orders
BEGIN
    SELECT RAISE(ABORT, 'payment order quote is immutable');
END;

CREATE TRIGGER payment_orders_no_delete
BEFORE DELETE ON payment_orders
BEGIN
    SELECT RAISE(ABORT, 'payment orders are retained for financial audit');
END;

CREATE TABLE payment_order_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    order_id TEXT NOT NULL REFERENCES payment_orders(id),
    event_type TEXT NOT NULL,
    actor TEXT NOT NULL,
    provider_event_type TEXT,
    provider_order_id TEXT,
    outcome TEXT NOT NULL,
    detail_json TEXT NOT NULL DEFAULT '{}',
    created_at REAL NOT NULL
);

CREATE INDEX idx_payment_order_events_order
ON payment_order_events(order_id, id DESC);

CREATE TRIGGER payment_order_events_no_update
BEFORE UPDATE ON payment_order_events
BEGIN
    SELECT RAISE(ABORT, 'payment order events are append-only');
END;

CREATE TRIGGER payment_order_events_no_delete
BEFORE DELETE ON payment_order_events
BEGIN
    SELECT RAISE(ABORT, 'payment order events are append-only');
END;

CREATE TABLE payment_webhook_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    event_fingerprint TEXT NOT NULL UNIQUE,
    provider TEXT NOT NULL CHECK (provider = 'revolut'),
    provider_event_type TEXT NOT NULL,
    provider_order_id TEXT,
    merchant_reference TEXT,
    signature_timestamp_ms INTEGER NOT NULL,
    received_at REAL NOT NULL,
    processed_at REAL,
    outcome TEXT NOT NULL DEFAULT 'RECEIVED',
    failure_reason TEXT
);

CREATE INDEX idx_payment_webhook_received
ON payment_webhook_events(received_at DESC);

CREATE TABLE real_credit_ledger (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id),
    entry_type TEXT NOT NULL CHECK (entry_type IN (
        'CREDIT_PURCHASE', 'GPU_USAGE', 'STORAGE_USAGE',
        'PROMOTIONAL_CREDIT', 'ADMIN_ADJUSTMENT', 'REFUND',
        'CHARGEBACK', 'CORRECTION', 'REVERSAL'
    )),
    amount_units INTEGER NOT NULL CHECK (amount_units != 0),
    balance_after_units INTEGER NOT NULL,
    idempotency_key TEXT NOT NULL UNIQUE,
    reference_type TEXT,
    reference_id TEXT,
    description TEXT NOT NULL,
    metadata_json TEXT NOT NULL DEFAULT '{}',
    created_by TEXT NOT NULL,
    created_at REAL NOT NULL
);

CREATE INDEX idx_real_credit_ledger_user_time
ON real_credit_ledger(user_id, created_at DESC, id DESC);
CREATE INDEX idx_real_credit_ledger_reference
ON real_credit_ledger(reference_type, reference_id);

CREATE TRIGGER real_credit_ledger_no_update
BEFORE UPDATE ON real_credit_ledger
BEGIN
    SELECT RAISE(ABORT, 'real credit ledger is append-only');
END;

CREATE TRIGGER real_credit_ledger_no_delete
BEFORE DELETE ON real_credit_ledger
BEGIN
    SELECT RAISE(ABORT, 'real credit ledger is append-only');
END;

CREATE TABLE real_usage_meter (
    usage_interval_id TEXT PRIMARY KEY REFERENCES usage_snapshots(usage_interval_id),
    deployment_id TEXT NOT NULL REFERENCES deployments(id),
    user_id TEXT NOT NULL REFERENCES users(id),
    charged_units INTEGER NOT NULL DEFAULT 0,
    last_cost_units INTEGER NOT NULL DEFAULT 0,
    updated_at REAL NOT NULL
);

CREATE INDEX idx_real_usage_meter_user
ON real_usage_meter(user_id, updated_at DESC);

CREATE TABLE invoice_records (
    id TEXT PRIMARY KEY,
    payment_order_id TEXT NOT NULL UNIQUE REFERENCES payment_orders(id),
    user_id TEXT NOT NULL REFERENCES users(id),
    provider TEXT NOT NULL CHECK (provider IN ('smartbill', 'mock')),
    company_key TEXT NOT NULL,
    series TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN (
        'PENDING_FISCAL_REVIEW', 'QUEUED', 'SUBMITTING', 'ISSUED',
        'FAILED', 'AMBIGUOUS', 'CREDITED', 'VOIDED'
    )),
    currency TEXT NOT NULL CHECK (currency IN ('RON', 'USD')),
    subtotal_minor INTEGER NOT NULL CHECK (subtotal_minor >= 0),
    tax_minor INTEGER NOT NULL CHECK (tax_minor >= 0),
    total_minor INTEGER NOT NULL CHECK (total_minor > 0),
    tax_treatment TEXT NOT NULL,
    tax_rate_basis_points INTEGER NOT NULL,
    customer_snapshot_json TEXT NOT NULL,
    lines_json TEXT NOT NULL,
    external_id TEXT,
    external_number TEXT UNIQUE,
    external_pdf_url TEXT,
    pdf_sha256 TEXT,
    attempt_count INTEGER NOT NULL DEFAULT 0,
    next_attempt_at REAL,
    locked_until REAL,
    last_error TEXT,
    issued_at REAL,
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL
);

CREATE INDEX idx_invoice_records_user
ON invoice_records(user_id, created_at DESC);
CREATE INDEX idx_invoice_records_retry
ON invoice_records(status, next_attempt_at);

CREATE TABLE invoice_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    invoice_id TEXT NOT NULL REFERENCES invoice_records(id),
    event_type TEXT NOT NULL,
    actor TEXT NOT NULL,
    detail_json TEXT NOT NULL DEFAULT '{}',
    created_at REAL NOT NULL
);

CREATE INDEX idx_invoice_events_invoice ON invoice_events(invoice_id, id DESC);

CREATE TRIGGER invoice_events_no_update
BEFORE UPDATE ON invoice_events
BEGIN SELECT RAISE(ABORT, 'invoice events are append-only'); END;

CREATE TRIGGER invoice_events_no_delete
BEFORE DELETE ON invoice_events
BEGIN SELECT RAISE(ABORT, 'invoice events are append-only'); END;

CREATE TABLE payment_refunds (
    id TEXT PRIMARY KEY,
    payment_order_id TEXT NOT NULL REFERENCES payment_orders(id),
    provider_refund_id TEXT UNIQUE,
    amount_minor INTEGER NOT NULL CHECK (amount_minor > 0),
    currency TEXT NOT NULL CHECK (currency IN ('RON', 'USD')),
    status TEXT NOT NULL CHECK (status IN ('REQUESTED', 'PENDING', 'COMPLETED', 'FAILED')),
    idempotency_key TEXT NOT NULL UNIQUE,
    reason TEXT NOT NULL,
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL
);

CREATE TABLE payment_disputes (
    id TEXT PRIMARY KEY,
    payment_order_id TEXT NOT NULL REFERENCES payment_orders(id),
    provider_dispute_id TEXT NOT NULL UNIQUE,
    amount_minor INTEGER NOT NULL CHECK (amount_minor > 0),
    currency TEXT NOT NULL CHECK (currency IN ('RON', 'USD')),
    status TEXT NOT NULL,
    reason TEXT NOT NULL DEFAULT '',
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL
);

CREATE TABLE billing_notification_events (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id),
    kind TEXT NOT NULL CHECK (kind IN (
        'LOW_BALANCE', 'BALANCE_EXHAUSTED', 'PAYMENT_CONFIRMED',
        'INVOICE_ISSUED', 'STORAGE_RETENTION_WARNING'
    )),
    deduplication_key TEXT NOT NULL UNIQUE,
    payload_json TEXT NOT NULL DEFAULT '{}',
    status TEXT NOT NULL DEFAULT 'PENDING_EMAIL_CREDENTIALS'
        CHECK (status IN ('PENDING_EMAIL_CREDENTIALS', 'QUEUED', 'SENT', 'FAILED')),
    created_at REAL NOT NULL,
    sent_at REAL
);

CREATE INDEX idx_billing_notification_user
ON billing_notification_events(user_id, created_at DESC);
