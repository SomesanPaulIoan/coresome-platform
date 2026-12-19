-- Extend the narrow ephemeral-key broker from terminal/files/Jupyter to the
-- guided application bridge. Rebuild the table because SQLite cannot alter a
-- CHECK constraint in place. Existing rows, IDs, expiry and revocations are
-- copied unchanged.

CREATE TABLE workspace_access_sessions_v2 (
    id TEXT PRIMARY KEY,
    instance_id TEXT NOT NULL REFERENCES instances(id) ON DELETE CASCADE,
    host_id TEXT NOT NULL REFERENCES hosts(host_id),
    tool TEXT NOT NULL
        CHECK (tool IN ('terminal', 'files', 'jupyter', 'application')),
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

INSERT INTO workspace_access_sessions_v2(
    id, instance_id, host_id, tool, public_key, key_fingerprint, state,
    command_id, endpoint_json, created_at, expires_at, revoked_at, error
)
SELECT
    id, instance_id, host_id, tool, public_key, key_fingerprint, state,
    command_id, endpoint_json, created_at, expires_at, revoked_at, error
FROM workspace_access_sessions;

DROP TABLE workspace_access_sessions;

ALTER TABLE workspace_access_sessions_v2
RENAME TO workspace_access_sessions;

CREATE INDEX idx_workspace_access_instance
ON workspace_access_sessions(instance_id, state, expires_at);

CREATE INDEX idx_workspace_access_host
ON workspace_access_sessions(host_id, state, expires_at);
