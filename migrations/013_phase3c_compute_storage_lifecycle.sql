-- Phase 3C separates a resumable compute allocation from the persistent
-- local encrypted workspace. Existing rows retain their original stop terms
-- until an operator or a new deployment explicitly selects storage-only stop.

ALTER TABLE allocations
ADD COLUMN compute_generation INTEGER NOT NULL DEFAULT 1;

ALTER TABLE instances
ADD COLUMN stop_mode TEXT NOT NULL DEFAULT 'retained_compute';

ALTER TABLE instances
ADD COLUMN compute_generation INTEGER NOT NULL DEFAULT 1;

ALTER TABLE instances
ADD COLUMN storage_state TEXT NOT NULL DEFAULT 'ACTIVE';

ALTER TABLE instances
ADD COLUMN compute_released_at REAL;

ALTER TABLE instances
ADD COLUMN storage_released_at REAL;

CREATE TABLE storage_allocations (
    id TEXT PRIMARY KEY,
    instance_id TEXT NOT NULL UNIQUE REFERENCES instances(id) ON DELETE CASCADE,
    host_id TEXT NOT NULL REFERENCES hosts(host_id),
    capacity_bytes INTEGER NOT NULL CHECK (capacity_bytes > 0),
    state TEXT NOT NULL
        CHECK (state IN (
            'ACTIVE', 'RETAINED', 'TERMINATING', 'RELEASED', 'FAILED'
        )),
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL,
    released_at REAL
);

CREATE INDEX idx_storage_allocations_host_state
ON storage_allocations(host_id, state);

INSERT INTO storage_allocations(
    id, instance_id, host_id, capacity_bytes, state,
    created_at, updated_at, released_at
)
SELECT
    'storage-' || i.id,
    i.id,
    i.host_id,
    CASE
        WHEN i.storage_bytes > 0 THEN i.storage_bytes
        ELSE i.disk_gb * 1073741824
    END,
    CASE
        WHEN i.status = 'TERMINATED' THEN 'RELEASED'
        WHEN i.status IN ('STOPPED', 'READY', 'STOPPING', 'STARTING')
            THEN 'RETAINED'
        WHEN i.status = 'FAILED' THEN 'FAILED'
        ELSE 'ACTIVE'
    END,
    i.created_at,
    i.updated_at,
    CASE WHEN i.status = 'TERMINATED' THEN i.terminated_at ELSE NULL END
FROM instances i
WHERE i.storage_bytes > 0 OR i.disk_gb > 0;

CREATE TABLE compute_releases (
    id TEXT PRIMARY KEY,
    instance_id TEXT NOT NULL REFERENCES instances(id) ON DELETE CASCADE,
    allocation_id TEXT NOT NULL,
    compute_generation INTEGER NOT NULL,
    gpu_uuids_json TEXT NOT NULL DEFAULT '[]',
    reason TEXT NOT NULL,
    mining_recovered INTEGER NOT NULL DEFAULT 0,
    released_at REAL NOT NULL
);

CREATE INDEX idx_compute_releases_instance_time
ON compute_releases(instance_id, released_at DESC);
