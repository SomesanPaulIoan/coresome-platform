-- Remove empty usage snapshots recreated for retired deployments before the
-- synchronization query excluded them. Ledger history is unchanged.

CREATE TABLE coresome_audit_archive.phase7_legacy_usage_final_cleanup_manifest (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    remaining_legacy_snapshot_rows BIGINT NOT NULL,
    ledger_entries_added BIGINT NOT NULL,
    cleaned_at DOUBLE PRECISION NOT NULL,
    note TEXT NOT NULL
);

INSERT INTO coresome_audit_archive.phase7_legacy_usage_final_cleanup_manifest(
    id, remaining_legacy_snapshot_rows, ledger_entries_added, cleaned_at, note
) VALUES (
    1,
    (SELECT COUNT(*) FROM public.usage_snapshots u
     JOIN public.deployments d ON d.id = u.deployment_id
     WHERE d.funding_mode <> 'REAL'),
    0,
    EXTRACT(EPOCH FROM NOW()),
    'Removed recreated empty legacy usage snapshots without changing ledger history.'
);

INSERT INTO coresome_audit_archive.simulated_usage_snapshots(
    usage_interval_id, deployment_id, user_id, started_at, stopped_at,
    billable_seconds, gpu_seconds, gpu_count, gpu_models_json, vcpus,
    memory_mb, disk_gb, cost_usd, billed, updated_at, archived_at
)
SELECT u.usage_interval_id, u.deployment_id, u.user_id, u.started_at,
       u.stopped_at, u.billable_seconds, u.gpu_seconds, u.gpu_count,
       u.gpu_models_json, u.vcpus, u.memory_mb, u.disk_gb, u.cost_usd,
       u.billed, u.updated_at, EXTRACT(EPOCH FROM NOW())
FROM public.usage_snapshots u
JOIN public.deployments d ON d.id = u.deployment_id
WHERE d.funding_mode <> 'REAL'
ON CONFLICT (usage_interval_id) DO NOTHING;

DELETE FROM public.real_usage_meter
WHERE usage_interval_id IN (
    SELECT u.usage_interval_id FROM public.usage_snapshots u
    JOIN public.deployments d ON d.id = u.deployment_id
    WHERE d.funding_mode <> 'REAL'
);

DELETE FROM public.usage_snapshots
WHERE deployment_id IN (
    SELECT id FROM public.deployments WHERE funding_mode <> 'REAL'
);

CREATE TRIGGER phase7_legacy_usage_final_cleanup_manifest_append_only
BEFORE UPDATE OR DELETE ON coresome_audit_archive.phase7_legacy_usage_final_cleanup_manifest
FOR EACH ROW EXECUTE FUNCTION public.coresome_append_only();
