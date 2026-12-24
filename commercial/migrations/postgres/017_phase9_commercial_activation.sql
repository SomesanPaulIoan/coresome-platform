-- Phase 9: auditable e-Factura status and proactive fiscal-threshold alerts.

ALTER TABLE invoice_records ADD COLUMN IF NOT EXISTS efactura_status TEXT NOT NULL DEFAULT 'REVIEW_REQUIRED';
ALTER TABLE invoice_records ADD COLUMN IF NOT EXISTS efactura_note TEXT NOT NULL DEFAULT '';
ALTER TABLE invoice_records ADD COLUMN IF NOT EXISTS efactura_evidence_ref TEXT NOT NULL DEFAULT '';
ALTER TABLE invoice_records ADD COLUMN IF NOT EXISTS efactura_updated_by TEXT;
ALTER TABLE invoice_records ADD COLUMN IF NOT EXISTS efactura_updated_at DOUBLE PRECISION;

CREATE TABLE IF NOT EXISTS fiscal_threshold_policies (
    id TEXT PRIMARY KEY,
    version BIGINT NOT NULL DEFAULT 1 CHECK (version >= 1),
    name TEXT NOT NULL,
    scope_type TEXT NOT NULL CHECK (scope_type IN (
        'EU_B2C_TBE', 'RO_PLATFORM_TURNOVER', 'COUNTRY_B2C',
        'COUNTRY_B2B', 'COUNTRY_ALL'
    )),
    scope_value TEXT NOT NULL DEFAULT '',
    threshold_amount_minor BIGINT CHECK (
        threshold_amount_minor IS NULL OR threshold_amount_minor > 0
    ),
    threshold_currency TEXT NOT NULL CHECK (threshold_currency IN ('RON', 'EUR', 'USD')),
    warning_percentages_json TEXT NOT NULL DEFAULT '[70,85,95,100]',
    enabled BIGINT NOT NULL DEFAULT 0 CHECK (enabled IN (0, 1)),
    legal_basis TEXT NOT NULL,
    resolution_requirement TEXT NOT NULL,
    evidence_ref TEXT NOT NULL,
    created_at DOUBLE PRECISION NOT NULL,
    updated_at DOUBLE PRECISION NOT NULL
);

CREATE TABLE IF NOT EXISTS fiscal_threshold_states (
    policy_id TEXT NOT NULL REFERENCES fiscal_threshold_policies(id) ON DELETE CASCADE,
    policy_version BIGINT NOT NULL,
    period_key TEXT NOT NULL,
    period_start_at DOUBLE PRECISION NOT NULL,
    period_end_at DOUBLE PRECISION NOT NULL,
    threshold_currency TEXT,
    threshold_amount_minor BIGINT,
    measured_net_minor BIGINT,
    converted_net_minor BIGINT,
    projected_period_end_minor BIGINT,
    source_totals_json TEXT NOT NULL DEFAULT '{}',
    utilization_basis_points BIGINT,
    highest_crossed_band BIGINT,
    last_notified_band BIGINT,
    conversion_json TEXT NOT NULL DEFAULT '{}',
    conversion_rate_date TEXT,
    conversion_source TEXT,
    conversion_response_sha256 TEXT,
    last_error TEXT,
    last_evaluated_at DOUBLE PRECISION NOT NULL,
    PRIMARY KEY (policy_id, period_key)
);

CREATE TABLE IF NOT EXISTS fiscal_threshold_notifications (
    id TEXT PRIMARY KEY,
    policy_id TEXT NOT NULL REFERENCES fiscal_threshold_policies(id) ON DELETE CASCADE,
    policy_version BIGINT NOT NULL,
    period_key TEXT NOT NULL,
    band_percent BIGINT NOT NULL CHECK (band_percent > 0),
    recipient_email TEXT NOT NULL,
    deduplication_key TEXT NOT NULL UNIQUE,
    created_at DOUBLE PRECISION NOT NULL,
    UNIQUE (policy_id, policy_version, period_key, band_percent)
);

CREATE INDEX IF NOT EXISTS idx_fiscal_threshold_states_evaluated
ON fiscal_threshold_states(last_evaluated_at DESC);

INSERT INTO fiscal_threshold_policies(
    id, version, name, scope_type, scope_value, threshold_amount_minor,
    threshold_currency, warning_percentages_json, enabled, legal_basis,
    resolution_requirement, evidence_ref, created_at, updated_at
) VALUES (
    'eu-tbe-b2c-10000-eur', 1,
    'EU cross-border B2C services threshold', 'EU_B2C_TBE', '',
    1000000, 'EUR', '[70,85,95,100]', 1,
    'Council Directive (EU) 2017/2455 and VAT Directive Article 59a; ANAF Form 085 guidance.',
    'Before exceeding EUR 10,000, register for Union OSS or obtain a written accountant decision on the applicable VAT treatment. Do not enable EU individual checkout from this alert alone.',
    'docs/PHASE_7_3_INTERNATIONAL_ACTIVATION_MATRIX.md', EXTRACT(EPOCH FROM NOW()), EXTRACT(EPOCH FROM NOW())
) ON CONFLICT (id) DO NOTHING;

INSERT INTO fiscal_threshold_policies(
    id, version, name, scope_type, scope_value, threshold_amount_minor,
    threshold_currency, warning_percentages_json, enabled, legal_basis,
    resolution_requirement, evidence_ref, created_at, updated_at
) VALUES (
    'ro-small-business-platform-turnover', 1,
    'Romanian small-business VAT threshold — Coresome platform turnover',
    'RO_PLATFORM_TURNOVER', '', NULL, 'RON', '[70,85,95,100]', 0,
    'Romanian small-business VAT exemption. The current statutory threshold and whether other ZECE LA GRILE S.R.L. revenue counts must be confirmed by the accountant.',
    'Enter the accountant-confirmed current RON threshold and scope before enabling this alert. This monitor covers Coresome payment turnover only.',
    'docs/PHASE_7_3_INTERNATIONAL_ACTIVATION_MATRIX.md', EXTRACT(EPOCH FROM NOW()), EXTRACT(EPOCH FROM NOW())
) ON CONFLICT (id) DO NOTHING;
