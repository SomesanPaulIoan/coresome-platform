ALTER TABLE instances
ADD COLUMN access_path_id TEXT NOT NULL DEFAULT '';

UPDATE instances
SET access_path_id = lower(hex(randomblob(16)))
WHERE access_path_id = '';

CREATE UNIQUE INDEX idx_instances_access_path
ON instances(access_path_id)
WHERE access_path_id <> '';

CREATE TABLE workspace_access_sessions (
    id TEXT PRIMARY KEY,
    instance_id TEXT NOT NULL REFERENCES instances(id) ON DELETE CASCADE,
    host_id TEXT NOT NULL REFERENCES hosts(host_id),
    tool TEXT NOT NULL
        CHECK (tool IN ('terminal', 'files', 'jupyter')),
    public_key TEXT NOT NULL,
    key_fingerprint TEXT NOT NULL,
    state TEXT NOT NULL
        CHECK (state IN ('REQUESTED', 'ACTIVE', 'REVOKING', 'REVOKED', 'FAILED')),
    command_id TEXT,
    endpoint_json TEXT NOT NULL DEFAULT '{}',
    created_at REAL NOT NULL,
    expires_at REAL NOT NULL,
    revoked_at REAL,
    error TEXT
);

CREATE INDEX idx_workspace_access_instance
ON workspace_access_sessions(instance_id, state, expires_at);

CREATE INDEX idx_workspace_access_host
ON workspace_access_sessions(host_id, state, expires_at);
