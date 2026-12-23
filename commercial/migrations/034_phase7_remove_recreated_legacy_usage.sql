-- Remove empty usage snapshots recreated for retired deployments during the
-- short interval before the synchronization query excluded them. Ledger
-- history is unchanged.

CREATE TABLE phase7_legacy_usage_final_cleanup_manifest (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    remaining_legacy_snapshot_rows BIGINT NOT NULL,
    ledger_entries_added BIGINT NOT NULL,
    cleaned_at REAL NOT NULL,
    note TEXT NOT NULL
);

INSERT INTO phase7_legacy_usage_final_cleanup_manifest(
    id, remaining_legacy_snapshot_rows, ledger_entries_added, cleaned_at, note
) VALUES (
    1,
    (SELECT COUNT(*) FROM usage_snapshots u
     JOIN deployments d ON d.id = u.deployment_id
     WHERE d.funding_mode <> 'REAL'),
    0,
    strftime('%s','now'),
    'Removed recreated empty legacy usage snapshots without changing ledger history.'
);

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

CREATE TRIGGER phase7_legacy_usage_final_cleanup_manifest_no_update
BEFORE UPDATE ON phase7_legacy_usage_final_cleanup_manifest
BEGIN SELECT RAISE(ABORT, 'final legacy usage cleanup manifest is immutable'); END;

CREATE TRIGGER phase7_legacy_usage_final_cleanup_manifest_no_delete
BEFORE DELETE ON phase7_legacy_usage_final_cleanup_manifest
BEGIN SELECT RAISE(ABORT, 'final legacy usage cleanup manifest is immutable'); END;
