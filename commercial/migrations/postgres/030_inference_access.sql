CREATE TABLE inference_access (
    deployment_id TEXT PRIMARY KEY REFERENCES deployments(id) ON DELETE CASCADE,
    enabled INTEGER NOT NULL DEFAULT 0 CHECK (enabled IN (0, 1)),
    requests BIGINT NOT NULL DEFAULT 0,
    successful BIGINT NOT NULL DEFAULT 0,
    input_tokens BIGINT NOT NULL DEFAULT 0,
    output_tokens BIGINT NOT NULL DEFAULT 0,
    token_samples BIGINT NOT NULL DEFAULT 0
);

CREATE TABLE inference_keys (
    id TEXT PRIMARY KEY,
    deployment_id TEXT NOT NULL REFERENCES inference_access(deployment_id) ON DELETE CASCADE,
    secret_hash TEXT NOT NULL UNIQUE,
    prefix TEXT NOT NULL,
    name TEXT NOT NULL,
    created_at DOUBLE PRECISION NOT NULL,
    expires_at DOUBLE PRECISION,
    last_used_at DOUBLE PRECISION,
    revoked_at DOUBLE PRECISION
);
CREATE INDEX inference_keys_deployment ON inference_keys(deployment_id, created_at DESC);

CREATE TABLE inference_activity (
    id TEXT PRIMARY KEY,
    deployment_id TEXT NOT NULL REFERENCES inference_access(deployment_id) ON DELETE CASCADE,
    finished_at DOUBLE PRECISION NOT NULL,
    outcome TEXT NOT NULL,
    latency_ms BIGINT NOT NULL,
    ttft_ms BIGINT,
    input_tokens BIGINT,
    output_tokens BIGINT
);
CREATE INDEX inference_activity_deployment ON inference_activity(deployment_id, finished_at DESC);
