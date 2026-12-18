CREATE TABLE access_grants (
    id TEXT PRIMARY KEY,
    code_hash TEXT NOT NULL UNIQUE,
    authorization_id TEXT NOT NULL,
    user_id TEXT NOT NULL,
    session_hash TEXT NOT NULL,
    deployment_id TEXT NOT NULL,
    infra_instance_id TEXT NOT NULL,
    workspace_path_id TEXT NOT NULL,
    tool TEXT NOT NULL CHECK (tool IN ('terminal', 'files', 'jupyter')),
    origin_role TEXT NOT NULL CHECK (origin_role IN ('workspace', 'jupyter')),
    created_at REAL NOT NULL,
    connect_expires_at REAL NOT NULL,
    session_expires_at REAL NOT NULL,
    consumed_at REAL,
    revoked_at REAL,
    revoke_reason TEXT
);

CREATE INDEX idx_access_grants_expiry
ON access_grants(connect_expires_at, consumed_at, revoked_at);

CREATE INDEX idx_access_grants_authorization
ON access_grants(authorization_id);

CREATE TABLE browser_sessions (
    id TEXT PRIMARY KEY,
    token_hash TEXT NOT NULL UNIQUE,
    grant_id TEXT NOT NULL REFERENCES access_grants(id) ON DELETE CASCADE,
    authorization_id TEXT NOT NULL,
    user_id TEXT NOT NULL,
    session_hash TEXT NOT NULL,
    deployment_id TEXT NOT NULL,
    infra_instance_id TEXT NOT NULL,
    workspace_path_id TEXT NOT NULL,
    tool TEXT NOT NULL CHECK (tool IN ('terminal', 'files', 'jupyter')),
    origin_role TEXT NOT NULL CHECK (origin_role IN ('workspace', 'jupyter')),
    csrf_token TEXT NOT NULL,
    created_at REAL NOT NULL,
    expires_at REAL NOT NULL,
    last_seen_at REAL NOT NULL,
    revoked_at REAL,
    revoke_reason TEXT
);

CREATE INDEX idx_browser_sessions_scope
ON browser_sessions(user_id, session_hash, deployment_id, revoked_at);

CREATE INDEX idx_browser_sessions_expiry
ON browser_sessions(expires_at, revoked_at);

CREATE TABLE gateway_audit (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    actor_user_id TEXT,
    action TEXT NOT NULL,
    target_type TEXT,
    target_id TEXT,
    outcome TEXT NOT NULL,
    ip_hash TEXT,
    detail_json TEXT NOT NULL DEFAULT '{}',
    created_at REAL NOT NULL
);

CREATE INDEX idx_gateway_audit_time
ON gateway_audit(created_at DESC);
