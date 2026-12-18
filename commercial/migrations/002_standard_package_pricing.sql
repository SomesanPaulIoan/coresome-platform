ALTER TABLE pricing ADD COLUMN pricing_version INTEGER NOT NULL DEFAULT 1;

UPDATE pricing SET pricing_version = 2;

ALTER TABLE offers ADD COLUMN nominal_vram_mb INTEGER NOT NULL DEFAULT 0;

CREATE TABLE standard_package_policy (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    vcpus_per_gpu INTEGER NOT NULL DEFAULT 8
        CHECK (vcpus_per_gpu >= 1 AND vcpus_per_gpu <= 64),
    ram_ratio_to_nominal_vram REAL NOT NULL DEFAULT 1.0
        CHECK (ram_ratio_to_nominal_vram >= 1.0),
    included_storage_gib_per_gpu INTEGER NOT NULL DEFAULT 20
        CHECK (included_storage_gib_per_gpu >= 0 AND included_storage_gib_per_gpu <= 1024),
    additional_storage_gib_month_usd REAL NOT NULL DEFAULT 0.03
        CHECK (additional_storage_gib_month_usd >= 0),
    policy_version INTEGER NOT NULL DEFAULT 1,
    updated_at REAL NOT NULL,
    updated_by TEXT
);

INSERT INTO standard_package_policy(
    id, vcpus_per_gpu, ram_ratio_to_nominal_vram,
    included_storage_gib_per_gpu, additional_storage_gib_month_usd,
    policy_version, updated_at
) VALUES (
    1, 8, 1.0, 20, 0.03, 1, strftime('%s','now')
);

ALTER TABLE usage_snapshots
ADD COLUMN charge_kind TEXT NOT NULL DEFAULT 'COMPUTE_RUNNING';

ALTER TABLE usage_snapshots
ADD COLUMN resource_rate_snapshot_json TEXT NOT NULL DEFAULT '{}';

CREATE INDEX idx_usage_snapshots_kind
ON usage_snapshots(deployment_id, charge_kind, started_at);
