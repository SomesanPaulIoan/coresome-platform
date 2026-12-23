-- Correct any real-ledger usage that an older application process accrued
-- from historical non-real deployments after migration 032. Historical ledger
-- rows are retained and compensated with append-only REVERSAL entries.

CREATE TABLE archive_simulated_usage_meters (
    archive_id INTEGER PRIMARY KEY AUTOINCREMENT,
    usage_interval_id TEXT NOT NULL UNIQUE,
    deployment_id TEXT NOT NULL,
    user_id TEXT NOT NULL,
    charged_units BIGINT NOT NULL,
    last_cost_units BIGINT NOT NULL,
    updated_at REAL NOT NULL,
    archived_at REAL NOT NULL
);

INSERT OR IGNORE INTO archive_simulated_usage_meters(
    usage_interval_id, deployment_id, user_id, charged_units,
    last_cost_units, updated_at, archived_at
)
SELECT m.usage_interval_id, m.deployment_id, m.user_id, m.charged_units,
       m.last_cost_units, m.updated_at, strftime('%s','now')
FROM real_usage_meter m
JOIN usage_snapshots u ON u.usage_interval_id = m.usage_interval_id
JOIN deployments d ON d.id = u.deployment_id
WHERE d.funding_mode <> 'REAL';

CREATE TABLE phase7_cleanup_remediation_manifest (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    legacy_snapshot_rows BIGINT NOT NULL,
    legacy_meter_rows BIGINT NOT NULL,
    erroneous_ledger_rows BIGINT NOT NULL,
    erroneous_net_units BIGINT NOT NULL,
    reversal_rows BIGINT NOT NULL,
    remediated_at REAL NOT NULL,
    note TEXT NOT NULL
);

INSERT INTO phase7_cleanup_remediation_manifest(
    id, legacy_snapshot_rows, legacy_meter_rows, erroneous_ledger_rows,
    erroneous_net_units, reversal_rows, remediated_at, note
)
SELECT
    1,
    (SELECT COUNT(*) FROM usage_snapshots u JOIN deployments d ON d.id = u.deployment_id WHERE d.funding_mode <> 'REAL'),
    (SELECT COUNT(*) FROM real_usage_meter m JOIN usage_snapshots u ON u.usage_interval_id = m.usage_interval_id JOIN deployments d ON d.id = u.deployment_id WHERE d.funding_mode <> 'REAL'),
    (SELECT COUNT(*) FROM real_credit_ledger l JOIN usage_snapshots u ON u.usage_interval_id = l.reference_id JOIN deployments d ON d.id = u.deployment_id WHERE d.funding_mode <> 'REAL' AND l.reference_type = 'usage_snapshot' AND l.entry_type IN ('GPU_USAGE', 'STORAGE_USAGE') AND l.amount_units < 0),
    (SELECT COALESCE(SUM(l.amount_units), 0) FROM real_credit_ledger l JOIN usage_snapshots u ON u.usage_interval_id = l.reference_id JOIN deployments d ON d.id = u.deployment_id WHERE d.funding_mode <> 'REAL' AND l.reference_type = 'usage_snapshot' AND l.entry_type IN ('GPU_USAGE', 'STORAGE_USAGE') AND l.amount_units < 0),
    (SELECT COUNT(*) FROM real_credit_ledger l JOIN usage_snapshots u ON u.usage_interval_id = l.reference_id JOIN deployments d ON d.id = u.deployment_id WHERE d.funding_mode <> 'REAL' AND l.reference_type = 'usage_snapshot' AND l.entry_type IN ('GPU_USAGE', 'STORAGE_USAGE') AND l.amount_units < 0),
    strftime('%s','now'),
    'Append-only reversal of usage rebilled from retired historical deployments.';

WITH legacy_bad AS (
    SELECT l.id, l.user_id, l.amount_units, l.reference_id,
           u.deployment_id, l.created_at
    FROM real_credit_ledger l
    JOIN usage_snapshots u ON u.usage_interval_id = l.reference_id
    JOIN deployments d ON d.id = u.deployment_id
    WHERE d.funding_mode <> 'REAL'
      AND l.reference_type = 'usage_snapshot'
      AND l.entry_type IN ('GPU_USAGE', 'STORAGE_USAGE')
      AND l.amount_units < 0
      AND NOT EXISTS (
          SELECT 1 FROM real_credit_ledger r
          WHERE r.idempotency_key = 'phase7-cleanup-reversal:' || l.id
      )
),
balances AS (
    SELECT user_id, COALESCE(SUM(amount_units), 0) AS balance_before
    FROM real_credit_ledger GROUP BY user_id
),
sequenced AS (
    SELECT b.*,
           ba.balance_before + SUM(-b.amount_units) OVER (
               PARTITION BY b.user_id ORDER BY b.created_at, b.id
           ) AS balance_after_units
    FROM legacy_bad b JOIN balances ba ON ba.user_id = b.user_id
)
INSERT INTO real_credit_ledger(
    id, user_id, entry_type, amount_units, balance_after_units,
    idempotency_key, reference_type, reference_id, description,
    metadata_json, created_by, created_at
)
SELECT
    'phase7-reversal-' || id,
    user_id,
    'REVERSAL',
    -amount_units,
    balance_after_units,
    'phase7-cleanup-reversal:' || id,
    'cleanup_correction',
    id,
    'Reverse legacy deployment usage incorrectly rebilled after Phase 7 cleanup',
    json_object('original_entry_id', id, 'deployment_id', deployment_id, 'snapshot_id', reference_id),
    'phase7_remediation',
    strftime('%s','now')
FROM sequenced;

INSERT OR IGNORE INTO archive_simulated_usage_snapshots(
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
WHERE d.funding_mode <> 'REAL';

DELETE FROM real_usage_meter
WHERE usage_interval_id IN (
    SELECT u.usage_interval_id FROM usage_snapshots u
    JOIN deployments d ON d.id = u.deployment_id
    WHERE d.funding_mode <> 'REAL'
);

DELETE FROM usage_snapshots
WHERE deployment_id IN (
    SELECT id FROM deployments WHERE funding_mode <> 'REAL'
);

CREATE TRIGGER archive_simulated_usage_meters_no_update
BEFORE UPDATE ON archive_simulated_usage_meters
BEGIN SELECT RAISE(ABORT, 'archived simulated usage meters are immutable'); END;

CREATE TRIGGER archive_simulated_usage_meters_no_delete
BEFORE DELETE ON archive_simulated_usage_meters
BEGIN SELECT RAISE(ABORT, 'archived simulated usage meters are immutable'); END;

CREATE TRIGGER phase7_cleanup_remediation_manifest_no_update
BEFORE UPDATE ON phase7_cleanup_remediation_manifest
BEGIN SELECT RAISE(ABORT, 'Phase 7 remediation manifest is immutable'); END;

CREATE TRIGGER phase7_cleanup_remediation_manifest_no_delete
BEFORE DELETE ON phase7_cleanup_remediation_manifest
BEGIN SELECT RAISE(ABORT, 'Phase 7 remediation manifest is immutable'); END;
