CREATE TABLE public_ssh_grants (
    id TEXT PRIMARY KEY,
    token_hash TEXT NOT NULL UNIQUE,
    route_username TEXT NOT NULL,
    key_type TEXT NOT NULL,
    key_base64 TEXT NOT NULL,
    key_fingerprint TEXT NOT NULL,
    user_id TEXT NOT NULL,
    deployment_id TEXT NOT NULL,
    infra_instance_id TEXT NOT NULL,
    key_id TEXT NOT NULL,
    ip_hash TEXT NOT NULL,
    created_at REAL NOT NULL,
    expires_at REAL NOT NULL,
    consumed_at REAL,
    revoked_at REAL,
    revoke_reason TEXT
);

CREATE INDEX idx_public_ssh_grants_scope
ON public_ssh_grants(user_id, deployment_id, key_fingerprint, revoked_at);

CREATE INDEX idx_public_ssh_grants_expiry
ON public_ssh_grants(expires_at, consumed_at, revoked_at);

CREATE TABLE public_ssh_leases (
    id TEXT PRIMARY KEY,
    grant_id TEXT NOT NULL REFERENCES public_ssh_grants(id) ON DELETE CASCADE,
    access_id TEXT NOT NULL UNIQUE,
    route_username TEXT NOT NULL,
    key_fingerprint TEXT NOT NULL,
    user_id TEXT NOT NULL,
    deployment_id TEXT NOT NULL,
    infra_instance_id TEXT NOT NULL,
    key_id TEXT NOT NULL,
    ip_hash TEXT NOT NULL,
    created_at REAL NOT NULL,
    expires_at REAL NOT NULL,
    last_seen_at REAL NOT NULL,
    closed_at REAL,
    revoked_at REAL,
    revoke_reason TEXT
);

CREATE INDEX idx_public_ssh_leases_scope
ON public_ssh_leases(user_id, deployment_id, key_fingerprint, revoked_at);

CREATE INDEX idx_public_ssh_leases_activity
ON public_ssh_leases(revoked_at, last_seen_at, expires_at);

CREATE TABLE public_ssh_rate_limits (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ip_hash TEXT NOT NULL,
    route_username TEXT NOT NULL,
    outcome TEXT NOT NULL,
    created_at REAL NOT NULL
);

CREATE INDEX idx_public_ssh_rate_limits_time
ON public_ssh_rate_limits(created_at);

CREATE INDEX idx_public_ssh_rate_limits_ip
ON public_ssh_rate_limits(ip_hash, created_at);

CREATE INDEX idx_public_ssh_rate_limits_route
ON public_ssh_rate_limits(route_username, created_at);
