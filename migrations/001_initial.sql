CREATE TABLE hosts (
    host_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    hostname TEXT,
    location TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'OFFLINE'
        CHECK (status IN ('ONLINE', 'OFFLINE', 'MAINTENANCE')),
    agent_version TEXT,
    cert_fingerprint TEXT UNIQUE,
    last_seen REAL,
    heartbeat_interval_s REAL NOT NULL DEFAULT 5,
    poll_interval_s REAL NOT NULL DEFAULT 2,
    cpu_model TEXT,
    cpu_threads INTEGER,
    memory_total_mb INTEGER,
    disk_total_gb REAL,
    disk_free_gb REAL,
    usable_vcpus INTEGER,
    usable_memory_mb INTEGER,
    usable_disk_gb REAL,
    network_json TEXT NOT NULL DEFAULT '{}',
    metadata_json TEXT NOT NULL DEFAULT '{}',
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL
);

CREATE TABLE enrollment_tokens (
    token_hash TEXT PRIMARY KEY,
    host_id TEXT NOT NULL,
    host_name TEXT NOT NULL,
    location TEXT NOT NULL,
    expires_at REAL NOT NULL,
    used_at REAL,
    created_at REAL NOT NULL
);

CREATE TABLE gpus (
    gpu_uuid TEXT PRIMARY KEY,
    host_id TEXT NOT NULL REFERENCES hosts(host_id) ON DELETE CASCADE,
    alias TEXT,
    pci_bus_id TEXT,
    model TEXT NOT NULL,
    vram_mb INTEGER NOT NULL,
    driver_version TEXT,
    state TEXT NOT NULL
        CHECK (state IN (
            'AVAILABLE', 'MINING', 'RESERVED', 'PROVISIONING', 'RENTED',
            'CLEANING', 'MAINTENANCE', 'UNHEALTHY', 'OFFLINE'
        )),
    desired_mining INTEGER NOT NULL DEFAULT 1,
    mining_enabled INTEGER,
    mining_active INTEGER,
    hashrate_hs REAL NOT NULL DEFAULT 0,
    accepted_shares INTEGER NOT NULL DEFAULT 0,
    rejected_shares INTEGER NOT NULL DEFAULT 0,
    temperature_c REAL,
    power_draw_w REAL,
    power_limit_w REAL,
    pcie_gen_current INTEGER,
    pcie_gen_max INTEGER,
    pcie_width_current INTEGER,
    pcie_width_max INTEGER,
    health_status TEXT NOT NULL DEFAULT 'unknown',
    health_detail TEXT,
    commercial_qualified INTEGER NOT NULL DEFAULT 1,
    qualification_reason TEXT,
    last_seen REAL,
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL
);

CREATE TABLE gpu_state_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    gpu_uuid TEXT NOT NULL REFERENCES gpus(gpu_uuid) ON DELETE CASCADE,
    from_state TEXT,
    to_state TEXT NOT NULL,
    reason TEXT NOT NULL,
    actor TEXT NOT NULL,
    instance_id TEXT,
    allocation_id TEXT,
    fence_token TEXT,
    created_at REAL NOT NULL
);

CREATE INDEX idx_gpu_state_events_gpu_time
    ON gpu_state_events(gpu_uuid, created_at DESC);

CREATE TABLE allocations (
    id TEXT PRIMARY KEY,
    instance_id TEXT NOT NULL UNIQUE,
    host_id TEXT NOT NULL REFERENCES hosts(host_id),
    requested_gpu_count INTEGER NOT NULL,
    vcpus INTEGER NOT NULL,
    memory_mb INTEGER NOT NULL,
    disk_gb INTEGER NOT NULL,
    image TEXT NOT NULL,
    status TEXT NOT NULL
        CHECK (status IN (
            'RESERVED', 'PREPARING', 'PROVISIONING', 'ACTIVE',
            'TERMINATING', 'RELEASED', 'FAILED'
        )),
    fence_token TEXT NOT NULL,
    idempotency_key TEXT UNIQUE NOT NULL,
    created_at REAL NOT NULL,
    prepared_at REAL,
    provisioned_at REAL,
    released_at REAL,
    error TEXT
);

CREATE TABLE instances (
    id TEXT PRIMARY KEY,
    allocation_id TEXT NOT NULL UNIQUE REFERENCES allocations(id),
    owner TEXT NOT NULL,
    name TEXT NOT NULL,
    host_id TEXT NOT NULL REFERENCES hosts(host_id),
    image TEXT NOT NULL,
    gpu_count INTEGER NOT NULL,
    vcpus INTEGER NOT NULL,
    memory_mb INTEGER NOT NULL,
    disk_gb INTEGER NOT NULL,
    ssh_public_key TEXT NOT NULL,
    env_json TEXT NOT NULL DEFAULT '{}',
    status TEXT NOT NULL
        CHECK (status IN (
            'PROVISIONING', 'READY', 'STOPPING', 'STOPPED',
            'STARTING', 'TERMINATING',
            'TERMINATED', 'FAILED', 'INTERRUPTED'
        )),
    status_reason TEXT,
    ssh_host TEXT,
    ssh_port INTEGER,
    container_name TEXT,
    created_at REAL NOT NULL,
    provisioning_started_at REAL,
    ready_at REAL,
    stopped_at REAL,
    terminated_at REAL,
    updated_at REAL NOT NULL,
    error TEXT
);

CREATE TABLE instance_gpus (
    instance_id TEXT NOT NULL REFERENCES instances(id) ON DELETE CASCADE,
    allocation_id TEXT NOT NULL REFERENCES allocations(id),
    gpu_uuid TEXT NOT NULL REFERENCES gpus(gpu_uuid),
    host_id TEXT NOT NULL,
    model TEXT NOT NULL,
    vram_mb INTEGER NOT NULL,
    PRIMARY KEY (instance_id, gpu_uuid)
);

CREATE TABLE gpu_claims (
    gpu_uuid TEXT PRIMARY KEY REFERENCES gpus(gpu_uuid),
    allocation_id TEXT NOT NULL REFERENCES allocations(id),
    instance_id TEXT NOT NULL REFERENCES instances(id),
    fence_token TEXT NOT NULL,
    created_at REAL NOT NULL
);

CREATE INDEX idx_gpu_claims_allocation ON gpu_claims(allocation_id);

CREATE TABLE commands (
    id TEXT PRIMARY KEY,
    host_id TEXT NOT NULL REFERENCES hosts(host_id),
    kind TEXT NOT NULL,
    allocation_id TEXT,
    instance_id TEXT,
    fence_token TEXT,
    idempotency_key TEXT NOT NULL UNIQUE,
    payload_json TEXT NOT NULL,
    state TEXT NOT NULL
        CHECK (state IN ('pending', 'inflight', 'completed', 'failed', 'cancelled')),
    attempts INTEGER NOT NULL DEFAULT 0,
    available_at REAL NOT NULL,
    claimed_at REAL,
    completed_at REAL,
    result_json TEXT,
    error TEXT,
    processed_at REAL,
    created_at REAL NOT NULL
);

CREATE INDEX idx_commands_claim
    ON commands(host_id, state, available_at, created_at);

CREATE TABLE usage_intervals (
    id TEXT PRIMARY KEY,
    instance_id TEXT NOT NULL REFERENCES instances(id),
    allocation_id TEXT NOT NULL,
    started_at REAL NOT NULL,
    stopped_at REAL,
    reason TEXT,
    gpu_count INTEGER NOT NULL,
    gpu_models_json TEXT NOT NULL,
    vcpus INTEGER NOT NULL,
    memory_mb INTEGER NOT NULL,
    disk_gb INTEGER NOT NULL
);

CREATE INDEX idx_usage_instance ON usage_intervals(instance_id, started_at);

CREATE TABLE instance_metrics (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    instance_id TEXT NOT NULL REFERENCES instances(id) ON DELETE CASCADE,
    collected_at REAL NOT NULL,
    container_state TEXT,
    running INTEGER NOT NULL DEFAULT 0,
    cpu_percent REAL,
    memory_mb REAL,
    disk_used_gb REAL,
    pids INTEGER,
    detail_json TEXT NOT NULL DEFAULT '{}'
);

CREATE INDEX idx_instance_metrics_instance_time
    ON instance_metrics(instance_id, collected_at DESC);

CREATE TABLE system_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at REAL NOT NULL,
    severity TEXT NOT NULL,
    kind TEXT NOT NULL,
    host_id TEXT,
    gpu_uuid TEXT,
    instance_id TEXT,
    message TEXT NOT NULL,
    detail_json TEXT NOT NULL DEFAULT '{}'
);

CREATE INDEX idx_system_events_time ON system_events(created_at DESC);

CREATE TABLE agent_releases (
    version TEXT PRIMARY KEY,
    sha256 TEXT NOT NULL,
    filename TEXT NOT NULL,
    active INTEGER NOT NULL DEFAULT 1,
    created_at REAL NOT NULL
);

