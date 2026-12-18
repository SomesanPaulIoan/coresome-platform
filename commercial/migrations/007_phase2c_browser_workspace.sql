ALTER TABLE ssh_keys
ADD COLUMN managed_kind TEXT
    CHECK (managed_kind IS NULL OR managed_kind = 'browser-only');

ALTER TABLE deployments
ADD COLUMN workspace_path_id TEXT NOT NULL DEFAULT '';

ALTER TABLE deployments
ADD COLUMN capabilities_json TEXT NOT NULL DEFAULT '[]';

UPDATE deployments
SET
    workspace_path_id = lower(hex(randomblob(16))),
    capabilities_json = COALESCE(
        (
            SELECT templates.capabilities_json
            FROM templates
            WHERE templates.id = deployments.template_id
        ),
        '[]'
    )
WHERE workspace_path_id = '';

CREATE UNIQUE INDEX idx_deployments_workspace_path
ON deployments(workspace_path_id)
WHERE workspace_path_id <> '';

CREATE TABLE workspace_sessions (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    session_hash TEXT NOT NULL,
    deployment_id TEXT NOT NULL REFERENCES deployments(id) ON DELETE CASCADE,
    tool TEXT NOT NULL
        CHECK (tool IN ('terminal', 'files', 'jupyter')),
    state TEXT NOT NULL DEFAULT 'ACTIVE'
        CHECK (state IN ('ACTIVE', 'REVOKED', 'EXPIRED')),
    created_at REAL NOT NULL,
    expires_at REAL NOT NULL,
    revoked_at REAL,
    revoke_reason TEXT
);

CREATE INDEX idx_workspace_sessions_deployment
ON workspace_sessions(deployment_id, state, expires_at);

CREATE INDEX idx_workspace_sessions_user
ON workspace_sessions(user_id, state, expires_at);

CREATE INDEX idx_workspace_sessions_login
ON workspace_sessions(session_hash, state, expires_at);
