CREATE TABLE model_cache_storage_reservations (
    command_id TEXT PRIMARY KEY REFERENCES commands(id),
    host_id TEXT NOT NULL REFERENCES hosts(host_id),
    cache_id TEXT NOT NULL,
    revision TEXT NOT NULL,
    manifest_sha256 TEXT NOT NULL,
    artifact_bytes BIGINT NOT NULL CHECK (artifact_bytes > 0),
    reserved_bytes BIGINT NOT NULL CHECK (reserved_bytes >= artifact_bytes),
    created_at DOUBLE PRECISION NOT NULL,
    expires_at DOUBLE PRECISION NOT NULL CHECK (expires_at > created_at),
    released_at DOUBLE PRECISION
);
CREATE UNIQUE INDEX model_cache_one_writer_per_host
ON model_cache_storage_reservations (host_id) WHERE released_at IS NULL;
