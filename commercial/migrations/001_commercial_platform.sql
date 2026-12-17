CREATE TABLE users (
    id TEXT PRIMARY KEY,
    email TEXT NOT NULL UNIQUE COLLATE NOCASE,
    display_name TEXT NOT NULL,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL DEFAULT 'customer'
        CHECK (role IN ('customer', 'admin')),
    status TEXT NOT NULL DEFAULT 'PENDING'
        CHECK (status IN ('PENDING', 'APPROVED', 'SUSPENDED', 'REJECTED')),
    email_verified INTEGER NOT NULL DEFAULT 0,
    failed_login_count INTEGER NOT NULL DEFAULT 0,
    login_locked_until REAL,
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL,
    approved_at REAL,
    approved_by TEXT,
    suspended_at REAL,
    suspension_reason TEXT,
    last_login_at REAL
);

CREATE TABLE sessions (
    token_hash TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    csrf_hash TEXT NOT NULL,
    created_at REAL NOT NULL,
    last_seen_at REAL NOT NULL,
    expires_at REAL NOT NULL,
    revoked_at REAL,
    ip_hash TEXT,
    user_agent TEXT
);

CREATE INDEX idx_sessions_user ON sessions(user_id, expires_at);

CREATE TABLE auth_rate_limits (
    key TEXT PRIMARY KEY,
    attempts INTEGER NOT NULL,
    window_started_at REAL NOT NULL,
    blocked_until REAL
);

CREATE TABLE account_tokens (
    token_hash TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    purpose TEXT NOT NULL CHECK (purpose IN ('verify_email', 'reset_password')),
    created_at REAL NOT NULL,
    expires_at REAL NOT NULL,
    used_at REAL
);

CREATE INDEX idx_account_tokens_user_purpose
ON account_tokens(user_id, purpose, expires_at);

CREATE TABLE invitations (
    code_hash TEXT PRIMARY KEY,
    email TEXT COLLATE NOCASE,
    created_by TEXT NOT NULL REFERENCES users(id),
    created_at REAL NOT NULL,
    expires_at REAL NOT NULL,
    used_by TEXT REFERENCES users(id),
    used_at REAL
);

CREATE TABLE ssh_keys (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    public_key TEXT NOT NULL,
    fingerprint TEXT NOT NULL,
    created_at REAL NOT NULL,
    last_used_at REAL,
    UNIQUE(user_id, public_key)
);

CREATE INDEX idx_ssh_keys_user ON ssh_keys(user_id, created_at DESC);

CREATE TABLE offers (
    public_id TEXT PRIMARY KEY,
    host_id TEXT NOT NULL,
    model TEXT NOT NULL,
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL,
    active INTEGER NOT NULL DEFAULT 1,
    UNIQUE(host_id, model)
);

CREATE TABLE pricing (
    model TEXT PRIMARY KEY,
    gpu_hour_usd REAL NOT NULL CHECK (gpu_hour_usd >= 0),
    vcpu_hour_usd REAL NOT NULL CHECK (vcpu_hour_usd >= 0),
    memory_gb_hour_usd REAL NOT NULL CHECK (memory_gb_hour_usd >= 0),
    storage_gb_hour_usd REAL NOT NULL CHECK (storage_gb_hour_usd >= 0),
    active INTEGER NOT NULL DEFAULT 1,
    updated_at REAL NOT NULL,
    updated_by TEXT
);

CREATE TABLE pricing_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    model TEXT NOT NULL,
    previous_json TEXT,
    new_json TEXT NOT NULL,
    actor_user_id TEXT NOT NULL,
    created_at REAL NOT NULL
);

CREATE TABLE templates (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    description TEXT NOT NULL,
    image TEXT NOT NULL,
    runtime_profile TEXT NOT NULL DEFAULT 'v2',
    qualification TEXT NOT NULL
        CHECK (qualification IN ('internal-qualified', 'pending')),
    qualified_hosts_json TEXT NOT NULL DEFAULT '[]',
    min_gpu_count INTEGER NOT NULL DEFAULT 1 CHECK (min_gpu_count >= 1),
    max_gpu_count INTEGER NOT NULL DEFAULT 6 CHECK (max_gpu_count <= 6),
    qualification_note TEXT NOT NULL,
    active INTEGER NOT NULL DEFAULT 1,
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL
);

CREATE TABLE deployments (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id),
    infra_instance_id TEXT UNIQUE,
    allocation_id TEXT,
    offer_public_id TEXT NOT NULL REFERENCES offers(public_id),
    host_id TEXT NOT NULL,
    model TEXT NOT NULL,
    template_id TEXT NOT NULL REFERENCES templates(id),
    name TEXT NOT NULL,
    gpu_count INTEGER NOT NULL,
    vcpus INTEGER NOT NULL,
    memory_mb INTEGER NOT NULL,
    storage_gb INTEGER NOT NULL,
    image TEXT NOT NULL,
    ssh_key_id TEXT NOT NULL REFERENCES ssh_keys(id),
    gpu_uuids_json TEXT NOT NULL DEFAULT '[]',
    status TEXT NOT NULL DEFAULT 'REQUESTING',
    status_reason TEXT,
    infra_idempotency_key TEXT NOT NULL UNIQUE,
    pricing_json TEXT NOT NULL,
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL,
    ready_at REAL,
    terminated_at REAL
);

CREATE INDEX idx_deployments_user_time
ON deployments(user_id, created_at DESC);

CREATE UNIQUE INDEX idx_deployments_user_client_idempotency
ON deployments(user_id, infra_idempotency_key);

CREATE TABLE restart_jobs (
    id TEXT PRIMARY KEY,
    deployment_id TEXT NOT NULL UNIQUE REFERENCES deployments(id) ON DELETE CASCADE,
    user_id TEXT NOT NULL REFERENCES users(id),
    state TEXT NOT NULL
        CHECK (state IN ('STOP_REQUESTED', 'WAITING_STOP', 'START_REQUESTED', 'COMPLETED', 'FAILED')),
    requested_at REAL NOT NULL,
    updated_at REAL NOT NULL,
    error TEXT
);

CREATE TABLE deployment_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    deployment_id TEXT NOT NULL REFERENCES deployments(id) ON DELETE CASCADE,
    kind TEXT NOT NULL,
    message TEXT NOT NULL,
    detail_json TEXT NOT NULL DEFAULT '{}',
    created_at REAL NOT NULL
);

CREATE INDEX idx_deployment_events_deployment
ON deployment_events(deployment_id, id DESC);

CREATE TABLE credit_accounts (
    user_id TEXT PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    balance_usd REAL NOT NULL DEFAULT 0,
    updated_at REAL NOT NULL
);

CREATE TABLE billing_entries (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id),
    kind TEXT NOT NULL
        CHECK (kind IN ('TEST_TOPUP', 'USAGE', 'ADJUSTMENT', 'REFUND')),
    amount_usd REAL NOT NULL,
    reference_id TEXT,
    description TEXT NOT NULL,
    metadata_json TEXT NOT NULL DEFAULT '{}',
    simulated INTEGER NOT NULL DEFAULT 1,
    created_at REAL NOT NULL
);

CREATE INDEX idx_billing_entries_user_time
ON billing_entries(user_id, created_at DESC);

CREATE UNIQUE INDEX idx_billing_entries_reference
ON billing_entries(user_id, kind, reference_id)
WHERE reference_id IS NOT NULL;

CREATE TABLE usage_snapshots (
    usage_interval_id TEXT PRIMARY KEY,
    deployment_id TEXT NOT NULL REFERENCES deployments(id) ON DELETE CASCADE,
    user_id TEXT NOT NULL REFERENCES users(id),
    started_at REAL NOT NULL,
    stopped_at REAL,
    billable_seconds REAL NOT NULL,
    gpu_seconds REAL NOT NULL,
    gpu_count INTEGER NOT NULL,
    gpu_models_json TEXT NOT NULL,
    vcpus INTEGER NOT NULL,
    memory_mb INTEGER NOT NULL,
    disk_gb INTEGER NOT NULL,
    cost_usd REAL NOT NULL,
    billed INTEGER NOT NULL DEFAULT 0,
    updated_at REAL NOT NULL
);

CREATE INDEX idx_usage_snapshots_user
ON usage_snapshots(user_id, started_at DESC);

CREATE TABLE audit_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    actor_user_id TEXT,
    actor_role TEXT,
    action TEXT NOT NULL,
    target_type TEXT,
    target_id TEXT,
    outcome TEXT NOT NULL DEFAULT 'success',
    ip_hash TEXT,
    user_agent TEXT,
    detail_json TEXT NOT NULL DEFAULT '{}',
    created_at REAL NOT NULL
);

CREATE INDEX idx_audit_events_time ON audit_events(created_at DESC);
CREATE INDEX idx_audit_events_actor ON audit_events(actor_user_id, created_at DESC);

INSERT INTO pricing(
    model, gpu_hour_usd, vcpu_hour_usd, memory_gb_hour_usd,
    storage_gb_hour_usd, updated_at
) VALUES
    ('NVIDIA GeForce RTX 4080', 0.18, 0.006, 0.0010, 0.0004, strftime('%s','now')),
    ('NVIDIA GeForce RTX 4080 SUPER', 0.20, 0.006, 0.0010, 0.0004, strftime('%s','now')),
    ('NVIDIA GeForce RTX 4090', 0.35, 0.006, 0.0010, 0.0004, strftime('%s','now')),
    ('NVIDIA GeForce RTX 5080', 0.27, 0.006, 0.0010, 0.0004, strftime('%s','now'));

INSERT INTO templates(
    id, name, description, image, qualification, qualified_hosts_json,
    min_gpu_count, max_gpu_count, qualification_note, created_at, updated_at
) VALUES
    (
        'ubuntu-cuda',
        'Ubuntu + CUDA',
        'Validated CUDA development environment with SSH access and encrypted workspace.',
        'coresome/cuda-ubuntu:phase1',
        'internal-qualified',
        '["rig1","rig2","rig3","rig4"]',
        1,
        6,
        'Cached on all four rigs and validated by the Phase 1 CUDA qualification matrix. Internal trusted testing only.',
        strftime('%s','now'),
        strftime('%s','now')
    ),
    (
        'pytorch-cuda',
        'PyTorch + CUDA',
        'PyTorch 2.9.1 with CUDA 12.8 and NCCL 2.27.5 for single- and multi-GPU work.',
        'coresome/pytorch-cuda:phase1',
        'internal-qualified',
        '["rig2","rig3"]',
        1,
        4,
        'Validated with RTX 4090 and RTX 5080 single-device, NCCL, and distributed workloads. Internal trusted testing only.',
        strftime('%s','now'),
        strftime('%s','now')
    ),
    (
        'jupyterlab',
        'JupyterLab',
        'JupyterLab 4.3.4 with a CUDA-enabled PyTorch environment.',
        'coresome/jupyterlab:phase1',
        'internal-qualified',
        '["rig2"]',
        1,
        1,
        'Started and verified with PyTorch CUDA on an assigned RTX 4090. Internal trusted testing only.',
        strftime('%s','now'),
        strftime('%s','now')
    ),
    (
        'vllm-cuda',
        'vLLM',
        'vLLM 0.33.0 for single-GPU and tensor-parallel serving on qualified RTX 4090 hosts.',
        'coresome/vllm-cuda:phase1',
        'internal-qualified',
        '["rig2"]',
        1,
        2,
        'Single-GPU and tensor-parallel two-GPU generation passed on Rig 2. Internal trusted testing only.',
        strftime('%s','now'),
        strftime('%s','now')
    ),
    (
        'comfyui',
        'ComfyUI',
        'Image and video generation workflow environment.',
        '',
        'pending',
        '[]',
        1,
        1,
        'Not deployable: no image has passed the infrastructure, runtime, and supply-chain qualification gates.',
        strftime('%s','now'),
        strftime('%s','now')
    );
