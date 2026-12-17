ALTER TABLE gpu_claims
ADD COLUMN previous_desired_mining INTEGER NOT NULL DEFAULT 1;

ALTER TABLE hosts
ADD COLUMN memory_available_mb INTEGER NOT NULL DEFAULT 0;

ALTER TABLE hosts
ADD COLUMN cpu_load_1m REAL NOT NULL DEFAULT 0;

ALTER TABLE allocations
ADD COLUMN reservation_expires_at REAL;

ALTER TABLE allocations
ADD COLUMN provisioning_deadline_at REAL;

CREATE UNIQUE INDEX idx_active_instance_ssh_port
ON instances(host_id, ssh_port)
WHERE ssh_port IS NOT NULL
  AND status IN (
    'PROVISIONING', 'READY', 'STOPPING', 'STOPPED',
    'STARTING', 'TERMINATING', 'INTERRUPTED'
  );

CREATE TABLE allocation_ports (
    host_id TEXT NOT NULL REFERENCES hosts(host_id) ON DELETE CASCADE,
    port INTEGER NOT NULL,
    allocation_id TEXT NOT NULL UNIQUE REFERENCES allocations(id) ON DELETE CASCADE,
    PRIMARY KEY (host_id, port)
);

INSERT INTO allocation_ports(host_id, port, allocation_id)
SELECT host_id, ssh_port, allocation_id
FROM instances
WHERE ssh_port IS NOT NULL
  AND status IN (
    'PROVISIONING', 'READY', 'STOPPING', 'STOPPED',
    'STARTING', 'TERMINATING', 'INTERRUPTED'
  );

CREATE TABLE agent_local_claims (
    host_id TEXT NOT NULL REFERENCES hosts(host_id) ON DELETE CASCADE,
    allocation_id TEXT NOT NULL,
    gpu_uuid TEXT NOT NULL,
    instance_id TEXT,
    desired_state TEXT,
    ssh_port INTEGER,
    first_seen_at REAL NOT NULL,
    observed_at REAL NOT NULL,
    PRIMARY KEY (host_id, allocation_id, gpu_uuid)
);

CREATE INDEX idx_agent_local_claims_host
ON agent_local_claims(host_id, observed_at);

CREATE INDEX idx_agent_local_claims_allocation
ON agent_local_claims(allocation_id);
