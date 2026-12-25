-- Legal operations foundation: immutable acceptances, consumer withdrawal,
-- account/privacy lifecycle, compensation cases, scoped legal holds, retention
-- controls and a role-separated vendor register.

ALTER TABLE users ADD COLUMN closed_at REAL;
ALTER TABLE users ADD COLUMN closure_reason TEXT;

CREATE TABLE legal_documents (
    id TEXT PRIMARY KEY,
    slug TEXT NOT NULL,
    title TEXT NOT NULL,
    category TEXT NOT NULL,
    version TEXT NOT NULL,
    language TEXT NOT NULL CHECK (language IN ('en', 'ro')),
    status TEXT NOT NULL CHECK (status IN ('STAGED', 'ACTIVE', 'RETIRED')),
    body_source TEXT NOT NULL,
    public_path TEXT NOT NULL,
    content_sha256 TEXT NOT NULL,
    required_at_registration INTEGER NOT NULL DEFAULT 0
        CHECK (required_at_registration IN (0, 1)),
    required_at_checkout INTEGER NOT NULL DEFAULT 0
        CHECK (required_at_checkout IN (0, 1)),
    published_at REAL,
    effective_at REAL,
    metadata_json TEXT NOT NULL DEFAULT '{}',
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL,
    UNIQUE(slug, version, language)
);

CREATE INDEX idx_legal_documents_active
ON legal_documents(status, slug, language, effective_at);

CREATE TRIGGER legal_documents_content_immutable
BEFORE UPDATE OF slug, title, category, version, language, body_source,
    public_path, content_sha256, required_at_registration, required_at_checkout
ON legal_documents
BEGIN
    SELECT RAISE(ABORT, 'legal document content and scope are immutable');
END;

CREATE TRIGGER legal_documents_no_delete
BEFORE DELETE ON legal_documents
BEGIN
    SELECT RAISE(ABORT, 'legal document versions are retained for audit');
END;

CREATE TABLE legal_acceptances (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id),
    document_id TEXT NOT NULL REFERENCES legal_documents(id),
    document_slug TEXT NOT NULL,
    document_version TEXT NOT NULL,
    language TEXT NOT NULL CHECK (language IN ('en', 'ro')),
    context TEXT NOT NULL CHECK (context IN ('REGISTRATION', 'CHECKOUT', 'REACCEPTANCE')),
    order_reference TEXT NOT NULL DEFAULT '',
    acceptance_kind TEXT NOT NULL CHECK (
        acceptance_kind IN ('CONTRACT_ACCEPTANCE', 'PRIVACY_ACKNOWLEDGEMENT', 'INCORPORATED_POLICY')
    ),
    evidence_key TEXT NOT NULL UNIQUE,
    content_sha256 TEXT NOT NULL,
    ip_hash TEXT NOT NULL DEFAULT '',
    user_agent TEXT NOT NULL DEFAULT '',
    evidence_json TEXT NOT NULL DEFAULT '{}',
    accepted_at REAL NOT NULL
);

CREATE INDEX idx_legal_acceptances_user
ON legal_acceptances(user_id, accepted_at DESC);
CREATE INDEX idx_legal_acceptances_order
ON legal_acceptances(order_reference, accepted_at DESC);

CREATE TRIGGER legal_acceptances_no_update
BEFORE UPDATE ON legal_acceptances
BEGIN
    SELECT RAISE(ABORT, 'legal acceptances are append-only');
END;

CREATE TRIGGER legal_acceptances_no_delete
BEFORE DELETE ON legal_acceptances
BEGIN
    SELECT RAISE(ABORT, 'legal acceptances are retained for audit');
END;

CREATE TABLE immediate_performance_consents (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id),
    contract_reference TEXT NOT NULL,
    service_type TEXT NOT NULL CHECK (service_type IN ('SERVICE_CREDIT_PURCHASE', 'GPU_INSTANCE', 'OTHER')),
    consent_version TEXT NOT NULL,
    statement TEXT NOT NULL,
    statement_sha256 TEXT NOT NULL,
    immediate_requested INTEGER NOT NULL CHECK (immediate_requested = 1),
    acknowledgement_given INTEGER NOT NULL CHECK (acknowledgement_given = 1),
    evidence_key TEXT NOT NULL UNIQUE,
    ip_hash TEXT NOT NULL DEFAULT '',
    user_agent TEXT NOT NULL DEFAULT '',
    evidence_json TEXT NOT NULL DEFAULT '{}',
    granted_at REAL NOT NULL,
    UNIQUE(user_id, contract_reference, consent_version)
);

CREATE INDEX idx_immediate_consents_user
ON immediate_performance_consents(user_id, granted_at DESC);

CREATE TRIGGER immediate_performance_consents_no_update
BEFORE UPDATE ON immediate_performance_consents
BEGIN
    SELECT RAISE(ABORT, 'immediate-performance consents are append-only');
END;

CREATE TRIGGER immediate_performance_consents_no_delete
BEFORE DELETE ON immediate_performance_consents
BEGIN
    SELECT RAISE(ABORT, 'immediate-performance consents are retained for audit');
END;

CREATE TABLE consumer_withdrawal_requests (
    id TEXT PRIMARY KEY,
    user_id TEXT REFERENCES users(id),
    contact_email_hash TEXT NOT NULL,
    consumer_name TEXT NOT NULL,
    contract_type TEXT NOT NULL CHECK (contract_type IN ('PAYMENT_ORDER', 'INSTANCE', 'OTHER')),
    contract_reference TEXT NOT NULL,
    service_description TEXT NOT NULL,
    request_source TEXT NOT NULL CHECK (request_source IN ('ONLINE', 'AUTHENTICATED', 'EMAIL')),
    request_reason TEXT NOT NULL DEFAULT '',
    submission_key TEXT NOT NULL UNIQUE,
    contract_matched INTEGER NOT NULL DEFAULT 0 CHECK (contract_matched IN (0, 1)),
    contract_started_at REAL,
    received_at REAL NOT NULL,
    period_expires_at REAL,
    status TEXT NOT NULL DEFAULT 'RECEIVED' CHECK (status IN (
        'RECEIVED', 'UNDER_REVIEW', 'NEEDS_INFORMATION', 'APPROVED',
        'COMPLETED', 'REJECTED'
    )),
    duplicate_of TEXT REFERENCES consumer_withdrawal_requests(id),
    immediate_consent_id TEXT REFERENCES immediate_performance_consents(id),
    decision_basis TEXT NOT NULL DEFAULT '',
    effective_at REAL,
    completed_at REAL,
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL
);

CREATE INDEX idx_withdrawal_user
ON consumer_withdrawal_requests(user_id, received_at DESC);
CREATE INDEX idx_withdrawal_status
ON consumer_withdrawal_requests(status, received_at ASC);

CREATE TABLE consumer_withdrawal_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    request_id TEXT NOT NULL REFERENCES consumer_withdrawal_requests(id),
    event_type TEXT NOT NULL,
    actor_user_id TEXT REFERENCES users(id),
    actor_role TEXT NOT NULL,
    detail_json TEXT NOT NULL DEFAULT '{}',
    created_at REAL NOT NULL
);

CREATE TRIGGER consumer_withdrawal_events_no_update
BEFORE UPDATE ON consumer_withdrawal_events
BEGIN
    SELECT RAISE(ABORT, 'withdrawal events are append-only');
END;

CREATE TRIGGER consumer_withdrawal_events_no_delete
BEFORE DELETE ON consumer_withdrawal_events
BEGIN
    SELECT RAISE(ABORT, 'withdrawal events are retained for audit');
END;

CREATE TABLE consumer_withdrawal_receipts (
    id TEXT PRIMARY KEY,
    request_id TEXT NOT NULL UNIQUE REFERENCES consumer_withdrawal_requests(id),
    receipt_reference TEXT NOT NULL UNIQUE,
    receipt_json TEXT NOT NULL,
    content_sha256 TEXT NOT NULL,
    issued_at REAL NOT NULL
);

CREATE TRIGGER consumer_withdrawal_receipts_no_update
BEFORE UPDATE ON consumer_withdrawal_receipts
BEGIN
    SELECT RAISE(ABORT, 'withdrawal receipts are immutable');
END;

CREATE TRIGGER consumer_withdrawal_receipts_no_delete
BEFORE DELETE ON consumer_withdrawal_receipts
BEGIN
    SELECT RAISE(ABORT, 'withdrawal receipts are retained for audit');
END;

CREATE TABLE account_closure_requests (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id),
    status TEXT NOT NULL DEFAULT 'REQUESTED' CHECK (status IN (
        'REQUESTED', 'UNDER_REVIEW', 'BLOCKED_ACTIVE_RESOURCES',
        'BLOCKED_LEGAL_HOLD', 'APPROVED', 'COMPLETED', 'CANCELLED', 'REJECTED'
    )),
    reason TEXT NOT NULL DEFAULT '',
    active_instance_count INTEGER NOT NULL DEFAULT 0 CHECK (active_instance_count >= 0),
    reviewed_by TEXT REFERENCES users(id),
    reviewed_at REAL,
    decision_note TEXT NOT NULL DEFAULT '',
    completed_at REAL,
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL
);

CREATE INDEX idx_account_closure_user
ON account_closure_requests(user_id, created_at DESC);
CREATE INDEX idx_account_closure_status
ON account_closure_requests(status, created_at ASC);

CREATE TABLE account_closure_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    request_id TEXT NOT NULL REFERENCES account_closure_requests(id),
    event_type TEXT NOT NULL,
    actor_user_id TEXT REFERENCES users(id),
    actor_role TEXT NOT NULL,
    detail_json TEXT NOT NULL DEFAULT '{}',
    created_at REAL NOT NULL
);

CREATE TRIGGER account_closure_events_no_update
BEFORE UPDATE ON account_closure_events
BEGIN
    SELECT RAISE(ABORT, 'account closure events are append-only');
END;

CREATE TRIGGER account_closure_events_no_delete
BEFORE DELETE ON account_closure_events
BEGIN
    SELECT RAISE(ABORT, 'account closure events are retained for audit');
END;

CREATE TABLE legal_holds (
    id TEXT PRIMARY KEY,
    user_id TEXT REFERENCES users(id),
    scope_type TEXT NOT NULL CHECK (scope_type IN ('ACCOUNT', 'DATA_CATEGORY')),
    data_category TEXT NOT NULL DEFAULT '',
    classification TEXT NOT NULL CHECK (classification IN (
        'FINANCIAL', 'SECURITY', 'LITIGATION', 'AUTHORITY', 'TAX', 'LEGAL_CLAIM'
    )),
    reason TEXT NOT NULL,
    authority_reference TEXT NOT NULL DEFAULT '',
    evidence_reference TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'ACTIVE' CHECK (status IN ('ACTIVE', 'RELEASED')),
    created_by TEXT NOT NULL REFERENCES users(id),
    created_at REAL NOT NULL,
    review_at REAL NOT NULL,
    released_by TEXT REFERENCES users(id),
    released_at REAL,
    release_reason TEXT NOT NULL DEFAULT ''
);

CREATE INDEX idx_legal_holds_user_status
ON legal_holds(user_id, status, created_at DESC);
CREATE INDEX idx_legal_holds_review
ON legal_holds(status, review_at);

CREATE TABLE legal_hold_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    hold_id TEXT NOT NULL REFERENCES legal_holds(id),
    event_type TEXT NOT NULL,
    actor_user_id TEXT NOT NULL REFERENCES users(id),
    detail_json TEXT NOT NULL DEFAULT '{}',
    created_at REAL NOT NULL
);

CREATE TRIGGER legal_hold_events_no_update
BEFORE UPDATE ON legal_hold_events
BEGIN
    SELECT RAISE(ABORT, 'legal hold events are append-only');
END;

CREATE TRIGGER legal_hold_events_no_delete
BEFORE DELETE ON legal_hold_events
BEGIN
    SELECT RAISE(ABORT, 'legal hold events are retained for audit');
END;

CREATE TABLE privacy_requests (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id),
    request_type TEXT NOT NULL CHECK (request_type IN (
        'ACCESS', 'EXPORT', 'DELETION', 'ERASURE', 'RECTIFICATION', 'RESTRICTION', 'OBJECTION'
    )),
    status TEXT NOT NULL DEFAULT 'RECEIVED' CHECK (status IN (
        'RECEIVED', 'VERIFYING', 'IN_PROGRESS', 'BLOCKED_ACTIVE_RESOURCES',
        'BLOCKED_LEGAL_HOLD', 'COMPLETED', 'PARTIALLY_COMPLETED', 'REJECTED', 'CANCELLED'
    )),
    details_json TEXT NOT NULL DEFAULT '{}',
    received_at REAL NOT NULL,
    due_at REAL NOT NULL,
    extended_until REAL,
    response_summary TEXT NOT NULL DEFAULT '',
    outcome_json TEXT NOT NULL DEFAULT '{}',
    completed_at REAL,
    updated_at REAL NOT NULL
);

CREATE INDEX idx_privacy_requests_user
ON privacy_requests(user_id, received_at DESC);
CREATE INDEX idx_privacy_requests_due
ON privacy_requests(status, due_at);

CREATE TABLE privacy_request_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    request_id TEXT NOT NULL REFERENCES privacy_requests(id),
    event_type TEXT NOT NULL,
    actor_user_id TEXT REFERENCES users(id),
    actor_role TEXT NOT NULL,
    detail_json TEXT NOT NULL DEFAULT '{}',
    created_at REAL NOT NULL
);

CREATE TRIGGER privacy_request_events_no_update
BEFORE UPDATE ON privacy_request_events
BEGIN
    SELECT RAISE(ABORT, 'privacy request events are append-only');
END;

CREATE TRIGGER privacy_request_events_no_delete
BEFORE DELETE ON privacy_request_events
BEGIN
    SELECT RAISE(ABORT, 'privacy request events are retained for audit');
END;

CREATE TABLE privacy_export_artifacts (
    id TEXT PRIMARY KEY,
    request_id TEXT NOT NULL UNIQUE REFERENCES privacy_requests(id),
    user_id TEXT NOT NULL REFERENCES users(id),
    payload_json TEXT NOT NULL,
    content_sha256 TEXT NOT NULL,
    created_at REAL NOT NULL,
    expires_at REAL NOT NULL
);

CREATE INDEX idx_privacy_export_expiry
ON privacy_export_artifacts(expires_at);

CREATE TABLE privacy_export_downloads (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    artifact_id TEXT NOT NULL REFERENCES privacy_export_artifacts(id),
    user_id TEXT NOT NULL REFERENCES users(id),
    downloaded_at REAL NOT NULL
);

CREATE TRIGGER privacy_export_downloads_no_update
BEFORE UPDATE ON privacy_export_downloads
BEGIN
    SELECT RAISE(ABORT, 'privacy export downloads are append-only');
END;

CREATE TRIGGER privacy_export_downloads_no_delete
BEFORE DELETE ON privacy_export_downloads
BEGIN
    SELECT RAISE(ABORT, 'privacy export downloads are retained for audit');
END;

CREATE TABLE compensation_cases (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id),
    case_type TEXT NOT NULL CHECK (case_type IN (
        'INFRASTRUCTURE_INCIDENT', 'BILLING_ERROR', 'DUPLICATE_CHARGE',
        'SERVICE_DISCONTINUATION', 'WITHDRAWAL', 'OTHER'
    )),
    status TEXT NOT NULL DEFAULT 'OPEN' CHECK (status IN (
        'OPEN', 'EVIDENCE_REQUIRED', 'UNDER_REVIEW', 'PROPOSED',
        'APPROVED', 'COMPLETED', 'REJECTED', 'WITHDRAWN'
    )),
    incident_reference TEXT NOT NULL DEFAULT '',
    deployment_id TEXT REFERENCES deployments(id),
    withdrawal_request_id TEXT UNIQUE REFERENCES consumer_withdrawal_requests(id),
    affected_start_at REAL,
    affected_end_at REAL,
    summary TEXT NOT NULL,
    evidence_json TEXT NOT NULL DEFAULT '{}',
    requested_remedy TEXT NOT NULL DEFAULT '',
    decision_basis TEXT NOT NULL DEFAULT '',
    reviewer_user_id TEXT REFERENCES users(id),
    approver_user_id TEXT REFERENCES users(id),
    approved_at REAL,
    completed_at REAL,
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL
);

CREATE INDEX idx_compensation_cases_user
ON compensation_cases(user_id, created_at DESC);
CREATE INDEX idx_compensation_cases_status
ON compensation_cases(status, updated_at ASC);

CREATE TABLE compensation_case_actions (
    id TEXT PRIMARY KEY,
    case_id TEXT NOT NULL REFERENCES compensation_cases(id),
    action_type TEXT NOT NULL CHECK (action_type IN (
        'CREDIT_RESTORE', 'MONETARY_REFUND', 'INVOICE_CORRECTION',
        'CHARGE_REVERSAL', 'NO_ACTION'
    )),
    status TEXT NOT NULL DEFAULT 'PROPOSED' CHECK (status IN (
        'PROPOSED', 'APPROVED', 'EXECUTING', 'EXECUTED',
        'FAILED', 'REJECTED', 'REVERSED'
    )),
    amount_units INTEGER,
    amount_minor INTEGER,
    currency TEXT CHECK (currency IS NULL OR currency IN ('USD', 'RON')),
    reference_type TEXT NOT NULL DEFAULT '',
    reference_id TEXT NOT NULL DEFAULT '',
    external_reference TEXT NOT NULL DEFAULT '',
    reason TEXT NOT NULL,
    idempotency_key TEXT NOT NULL UNIQUE,
    evidence_json TEXT NOT NULL DEFAULT '{}',
    outcome_json TEXT NOT NULL DEFAULT '{}',
    created_by TEXT NOT NULL REFERENCES users(id),
    approved_by TEXT REFERENCES users(id),
    approved_at REAL,
    executed_by TEXT REFERENCES users(id),
    executed_at REAL,
    failed_at REAL,
    failure_reason TEXT NOT NULL DEFAULT '',
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL
);

CREATE INDEX idx_compensation_actions_case
ON compensation_case_actions(case_id, created_at ASC);

CREATE TABLE compensation_case_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    case_id TEXT NOT NULL REFERENCES compensation_cases(id),
    action_id TEXT REFERENCES compensation_case_actions(id),
    event_type TEXT NOT NULL,
    actor_user_id TEXT REFERENCES users(id),
    actor_role TEXT NOT NULL,
    detail_json TEXT NOT NULL DEFAULT '{}',
    created_at REAL NOT NULL
);

CREATE TRIGGER compensation_case_events_no_update
BEFORE UPDATE ON compensation_case_events
BEGIN
    SELECT RAISE(ABORT, 'compensation case events are append-only');
END;

CREATE TRIGGER compensation_case_events_no_delete
BEFORE DELETE ON compensation_case_events
BEGIN
    SELECT RAISE(ABORT, 'compensation case events are retained for audit');
END;

CREATE TABLE retention_policies (
    data_class TEXT PRIMARY KEY,
    description TEXT NOT NULL,
    retention_days INTEGER NOT NULL CHECK (retention_days BETWEEN 1 AND 36500),
    minimum_days INTEGER NOT NULL CHECK (minimum_days BETWEEN 1 AND 36500),
    enabled INTEGER NOT NULL DEFAULT 0 CHECK (enabled IN (0, 1)),
    legal_basis TEXT NOT NULL,
    last_run_at REAL,
    last_deleted_count INTEGER NOT NULL DEFAULT 0,
    updated_by TEXT REFERENCES users(id),
    updated_at REAL NOT NULL,
    CHECK (retention_days >= minimum_days)
);

CREATE TABLE retention_runs (
    id TEXT PRIMARY KEY,
    actor_user_id TEXT,
    actor_role TEXT NOT NULL,
    dry_run INTEGER NOT NULL CHECK (dry_run IN (0, 1)),
    started_at REAL NOT NULL,
    completed_at REAL,
    total_candidates INTEGER NOT NULL DEFAULT 0,
    total_deleted INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL CHECK (status IN ('RUNNING', 'COMPLETED', 'FAILED')),
    policy_snapshot_json TEXT NOT NULL,
    error TEXT NOT NULL DEFAULT ''
);

CREATE TABLE retention_run_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT NOT NULL REFERENCES retention_runs(id),
    data_class TEXT NOT NULL,
    retention_days INTEGER NOT NULL,
    candidates INTEGER NOT NULL,
    deleted INTEGER NOT NULL,
    held_skipped INTEGER NOT NULL,
    detail_json TEXT NOT NULL DEFAULT '{}'
);

CREATE TRIGGER retention_run_items_no_update
BEFORE UPDATE ON retention_run_items
BEGIN
    SELECT RAISE(ABORT, 'retention run items are append-only');
END;

CREATE TRIGGER retention_run_items_no_delete
BEFORE DELETE ON retention_run_items
BEGIN
    SELECT RAISE(ABORT, 'retention run items are retained for audit');
END;

CREATE TABLE data_processing_vendors (
    id TEXT PRIMARY KEY,
    vendor_name TEXT NOT NULL,
    legal_entity TEXT NOT NULL,
    role TEXT NOT NULL CHECK (role IN (
        'PROCESSOR', 'INDEPENDENT_CONTROLLER', 'PROCESSOR_AND_CONTROLLER',
        'INFRASTRUCTURE_PROVIDER', 'PUBLIC_SOURCE_OR_AUTHORITY'
    )),
    service_purpose TEXT NOT NULL,
    data_categories TEXT NOT NULL,
    data_subjects TEXT NOT NULL,
    processing_location TEXT NOT NULL,
    transfer_mechanism TEXT NOT NULL,
    contract_status TEXT NOT NULL CHECK (contract_status IN (
        'VERIFIED_EXECUTED', 'PUBLIC_TERMS_ONLY', 'CONTRACT_CONFIRMATION_REQUIRED',
        'NOT_A_SUBPROCESSOR'
    )),
    verification_status TEXT NOT NULL CHECK (verification_status IN (
        'VERIFIED_PUBLIC', 'VERIFIED_CORESOME_EVIDENCE', 'EXTERNAL_ACTION_REQUIRED'
    )),
    evidence_url TEXT NOT NULL,
    evidence_reference TEXT NOT NULL DEFAULT '',
    owner_role TEXT NOT NULL,
    verified_at REAL NOT NULL,
    next_review_at REAL NOT NULL,
    notes TEXT NOT NULL DEFAULT '',
    updated_by TEXT REFERENCES users(id),
    updated_at REAL NOT NULL
);

CREATE TABLE vendor_review_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    vendor_id TEXT NOT NULL REFERENCES data_processing_vendors(id),
    actor_user_id TEXT NOT NULL REFERENCES users(id),
    event_type TEXT NOT NULL,
    detail_json TEXT NOT NULL DEFAULT '{}',
    created_at REAL NOT NULL
);

CREATE TRIGGER vendor_review_events_no_update
BEFORE UPDATE ON vendor_review_events
BEGIN
    SELECT RAISE(ABORT, 'vendor review events are append-only');
END;

CREATE TRIGGER vendor_review_events_no_delete
BEFORE DELETE ON vendor_review_events
BEGIN
    SELECT RAISE(ABORT, 'vendor review events are retained for audit');
END;
