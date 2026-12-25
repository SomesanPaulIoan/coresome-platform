-- Durable per-account automatic instance numbering and lifecycle metadata.
ALTER TABLE deployments
ADD COLUMN name_source TEXT NOT NULL DEFAULT 'custom'
CHECK (name_source IN ('custom', 'automatic'));

CREATE TABLE instance_name_sequences (
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    base_name TEXT NOT NULL,
    last_suffix INTEGER NOT NULL CHECK (last_suffix >= 0),
    updated_at DOUBLE PRECISION NOT NULL,
    PRIMARY KEY (user_id, base_name)
);

CREATE TABLE instance_name_reservations (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    base_name TEXT NOT NULL,
    name TEXT NOT NULL,
    created_at DOUBLE PRECISION NOT NULL,
    deployed_at DOUBLE PRECISION,
    UNIQUE(user_id, name)
);

CREATE INDEX idx_instance_name_reservations_user_created
ON instance_name_reservations(user_id, created_at DESC);

CREATE UNIQUE INDEX idx_deployments_user_automatic_name
ON deployments(user_id, name)
WHERE name_source = 'automatic';

CREATE INDEX idx_deployments_lifecycle_status
ON deployments(status, infra_instance_id)
WHERE status IN ('REQUESTING', 'PROVISIONING', 'STARTING', 'STOPPING', 'TERMINATING');
