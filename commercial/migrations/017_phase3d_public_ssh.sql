-- Phase 3D public SSH ingress.
--
-- Keys are revoked rather than deleted so historical deployment foreign keys,
-- audit records, and private-path rollback data remain intact. Public SSH
-- authorization consults only active account keys and the independent
-- deployment route, so browser-only deployments can gain SSH later without
-- recreation or changes inside the workload container.

ALTER TABLE ssh_keys ADD COLUMN revoked_at REAL;
ALTER TABLE ssh_keys ADD COLUMN revoked_reason TEXT;

ALTER TABLE deployments ADD COLUMN public_ssh_route TEXT;

UPDATE deployments
SET public_ssh_route = 'cs-' || lower(hex(randomblob(10)))
WHERE public_ssh_route IS NULL;

CREATE UNIQUE INDEX idx_deployments_public_ssh_route
ON deployments(public_ssh_route)
WHERE public_ssh_route IS NOT NULL;

CREATE INDEX idx_ssh_keys_active_user
ON ssh_keys(user_id, fingerprint, created_at DESC)
WHERE revoked_at IS NULL;
