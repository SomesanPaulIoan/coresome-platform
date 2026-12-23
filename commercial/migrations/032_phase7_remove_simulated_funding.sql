-- Final removal of simulated customer funding. Legacy balances and billing
-- entries are preserved verbatim in immutable audit tables, then removed from
-- the operational schema. New deployments may only use the real ledger plus
-- authorized promotional credits.

CREATE TABLE archive_simulated_credit_accounts (
    archive_id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id TEXT NOT NULL,
    balance_usd REAL NOT NULL,
    updated_at REAL NOT NULL,
    archived_at REAL NOT NULL
);

INSERT INTO archive_simulated_credit_accounts(
    user_id, balance_usd, updated_at, archived_at
)
SELECT user_id, balance_usd, updated_at, strftime('%s','now')
FROM credit_accounts;

CREATE TABLE archive_simulated_billing_entries (
    archive_id INTEGER PRIMARY KEY AUTOINCREMENT,
    id TEXT NOT NULL UNIQUE,
    user_id TEXT NOT NULL,
    kind TEXT NOT NULL,
    amount_usd REAL NOT NULL,
    description TEXT NOT NULL,
    reference_id TEXT,
    metadata_json TEXT NOT NULL,
    simulated INTEGER NOT NULL,
    created_at REAL NOT NULL,
    archived_at REAL NOT NULL
);

INSERT INTO archive_simulated_billing_entries(
    id, user_id, kind, amount_usd, description, reference_id,
    metadata_json, simulated, created_at, archived_at
)
SELECT id, user_id, kind, amount_usd, description, reference_id,
       metadata_json, simulated, created_at, strftime('%s','now')
FROM billing_entries;

CREATE TABLE archive_simulated_usage_snapshots (
    archive_id INTEGER PRIMARY KEY AUTOINCREMENT,
    usage_interval_id TEXT NOT NULL UNIQUE,
    deployment_id TEXT NOT NULL,
    user_id TEXT NOT NULL,
    started_at REAL NOT NULL,
    stopped_at REAL,
    billable_seconds REAL NOT NULL,
    gpu_seconds REAL NOT NULL,
    gpu_count INTEGER NOT NULL,
    gpu_models_json TEXT NOT NULL,
    vcpus INTEGER NOT NULL,
    memory_mb INTEGER NOT NULL,
    disk_gb INTEGER NOT NULL,
    cost_usd REAL NOT NULL,
    billed INTEGER NOT NULL,
    updated_at REAL NOT NULL,
    archived_at REAL NOT NULL
);

INSERT INTO archive_simulated_usage_snapshots(
    usage_interval_id, deployment_id, user_id, started_at, stopped_at,
    billable_seconds, gpu_seconds, gpu_count, gpu_models_json, vcpus,
    memory_mb, disk_gb, cost_usd, billed, updated_at, archived_at
)
SELECT u.usage_interval_id, u.deployment_id, u.user_id, u.started_at,
       u.stopped_at, u.billable_seconds, u.gpu_seconds, u.gpu_count,
       u.gpu_models_json, u.vcpus, u.memory_mb, u.disk_gb, u.cost_usd,
       u.billed, u.updated_at, strftime('%s','now')
FROM usage_snapshots u
JOIN deployments d ON d.id = u.deployment_id
WHERE d.funding_mode = 'SIMULATED';

CREATE TABLE archive_simulated_audit_events (
    archive_id INTEGER PRIMARY KEY AUTOINCREMENT,
    original_id INTEGER NOT NULL UNIQUE,
    actor_user_id TEXT,
    actor_role TEXT,
    action TEXT NOT NULL,
    target_type TEXT,
    target_id TEXT,
    outcome TEXT NOT NULL,
    ip_hash TEXT,
    user_agent TEXT,
    detail_json TEXT NOT NULL,
    created_at REAL NOT NULL,
    archived_at REAL NOT NULL
);

INSERT INTO archive_simulated_audit_events(
    original_id, actor_user_id, actor_role, action, target_type, target_id,
    outcome, ip_hash, user_agent, detail_json, created_at, archived_at
)
SELECT id, actor_user_id, actor_role, action, target_type, target_id,
       outcome, ip_hash, user_agent, detail_json, created_at,
       strftime('%s','now')
FROM audit_events
WHERE action IN ('billing.test_topup', 'admin.credit_adjusted');

CREATE TABLE archive_simulated_deployment_events (
    archive_id INTEGER PRIMARY KEY AUTOINCREMENT,
    original_id INTEGER NOT NULL UNIQUE,
    deployment_id TEXT NOT NULL,
    kind TEXT NOT NULL,
    message TEXT NOT NULL,
    detail_json TEXT NOT NULL,
    created_at REAL NOT NULL,
    archived_at REAL NOT NULL
);

INSERT INTO archive_simulated_deployment_events(
    original_id, deployment_id, kind, message, detail_json, created_at,
    archived_at
)
SELECT e.id, e.deployment_id, e.kind, e.message, e.detail_json,
       e.created_at, strftime('%s','now')
FROM deployment_events e
JOIN deployments d ON d.id = e.deployment_id
WHERE d.funding_mode = 'SIMULATED' AND e.kind = 'balance_exhausted_stop';

CREATE TABLE simulated_funding_removal_manifest (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    credit_account_rows BIGINT NOT NULL,
    credit_account_total_usd REAL NOT NULL,
    billing_entry_rows BIGINT NOT NULL,
    billing_entry_total_usd REAL NOT NULL,
    usage_snapshot_rows BIGINT NOT NULL,
    usage_snapshot_total_usd REAL NOT NULL,
    audit_event_rows BIGINT NOT NULL,
    deployment_event_rows BIGINT NOT NULL,
    archived_at REAL NOT NULL,
    note TEXT NOT NULL
);

INSERT INTO simulated_funding_removal_manifest(
    id, credit_account_rows, credit_account_total_usd,
    billing_entry_rows, billing_entry_total_usd,
    usage_snapshot_rows, usage_snapshot_total_usd,
    audit_event_rows, deployment_event_rows, archived_at, note
)
VALUES (
    1,
    (SELECT COUNT(*) FROM archive_simulated_credit_accounts),
    (SELECT COALESCE(SUM(balance_usd), 0) FROM archive_simulated_credit_accounts),
    (SELECT COUNT(*) FROM archive_simulated_billing_entries),
    (SELECT COALESCE(SUM(amount_usd), 0) FROM archive_simulated_billing_entries),
    (SELECT COUNT(*) FROM archive_simulated_usage_snapshots),
    (SELECT COALESCE(SUM(cost_usd), 0) FROM archive_simulated_usage_snapshots),
    (SELECT COUNT(*) FROM archive_simulated_audit_events),
    (SELECT COUNT(*) FROM archive_simulated_deployment_events),
    strftime('%s','now'),
    'Historical simulated funding archive only. Non-spendable; never part of the paid or promotional ledgers.'
);

CREATE TRIGGER archive_simulated_credit_accounts_no_update
BEFORE UPDATE ON archive_simulated_credit_accounts
BEGIN
    SELECT RAISE(ABORT, 'archived simulated balances are immutable');
END;

CREATE TRIGGER archive_simulated_credit_accounts_no_delete
BEFORE DELETE ON archive_simulated_credit_accounts
BEGIN
    SELECT RAISE(ABORT, 'archived simulated balances are immutable');
END;

CREATE TRIGGER archive_simulated_billing_entries_no_update
BEFORE UPDATE ON archive_simulated_billing_entries
BEGIN
    SELECT RAISE(ABORT, 'archived simulated billing entries are immutable');
END;

CREATE TRIGGER archive_simulated_billing_entries_no_delete
BEFORE DELETE ON archive_simulated_billing_entries
BEGIN
    SELECT RAISE(ABORT, 'archived simulated billing entries are immutable');
END;

CREATE TRIGGER archive_simulated_usage_snapshots_no_update
BEFORE UPDATE ON archive_simulated_usage_snapshots
BEGIN
    SELECT RAISE(ABORT, 'archived simulated usage is immutable');
END;

CREATE TRIGGER archive_simulated_usage_snapshots_no_delete
BEFORE DELETE ON archive_simulated_usage_snapshots
BEGIN
    SELECT RAISE(ABORT, 'archived simulated usage is immutable');
END;

CREATE TRIGGER archive_simulated_audit_events_no_update
BEFORE UPDATE ON archive_simulated_audit_events
BEGIN
    SELECT RAISE(ABORT, 'archived simulated audit events are immutable');
END;

CREATE TRIGGER archive_simulated_audit_events_no_delete
BEFORE DELETE ON archive_simulated_audit_events
BEGIN
    SELECT RAISE(ABORT, 'archived simulated audit events are immutable');
END;

CREATE TRIGGER archive_simulated_deployment_events_no_update
BEFORE UPDATE ON archive_simulated_deployment_events
BEGIN
    SELECT RAISE(ABORT, 'archived simulated deployment events are immutable');
END;

CREATE TRIGGER archive_simulated_deployment_events_no_delete
BEFORE DELETE ON archive_simulated_deployment_events
BEGIN
    SELECT RAISE(ABORT, 'archived simulated deployment events are immutable');
END;

DELETE FROM usage_snapshots
WHERE deployment_id IN (
    SELECT id FROM deployments WHERE funding_mode = 'SIMULATED'
);

DELETE FROM audit_events
WHERE action IN ('billing.test_topup', 'admin.credit_adjusted');

DELETE FROM deployment_events
WHERE kind = 'balance_exhausted_stop'
  AND deployment_id IN (
      SELECT id FROM deployments WHERE funding_mode = 'SIMULATED'
  );

DROP TABLE billing_entries;
DROP TABLE credit_accounts;

CREATE TRIGGER deployments_real_funding_insert
BEFORE INSERT ON deployments
WHEN NEW.funding_mode <> 'REAL'
BEGIN
    SELECT RAISE(ABORT, 'simulated deployment funding has been removed');
END;

CREATE TRIGGER deployments_real_funding_update
BEFORE UPDATE OF funding_mode ON deployments
WHEN NEW.funding_mode <> 'REAL'
BEGIN
    SELECT RAISE(ABORT, 'simulated deployment funding has been removed');
END;
