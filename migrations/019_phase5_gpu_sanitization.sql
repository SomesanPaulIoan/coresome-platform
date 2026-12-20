-- Phase 5 append-only sanitization evidence. Passing an isolated canary may
-- promote the exact physical GPU only when the complete evidence contract is
-- present; failures automatically quarantine that GPU UUID.

CREATE TABLE gpu_sanitization_evidence (
    id TEXT PRIMARY KEY,
    gpu_uuid TEXT NOT NULL REFERENCES gpus(gpu_uuid),
    host_id TEXT NOT NULL,
    procedure TEXT NOT NULL,
    procedure_version TEXT NOT NULL,
    scope TEXT NOT NULL CHECK (scope IN ('ISOLATED_CANARY', 'APPROVED_MAINTENANCE')),
    outcome TEXT NOT NULL CHECK (outcome IN (
        'PASSED', 'FAILED', 'RECOVERY_REQUIRED', 'UNSUPPORTED'
    )),
    synthetic_marker_hash TEXT,
    evidence_sha256 TEXT NOT NULL CHECK (length(evidence_sha256) = 64),
    evidence_json TEXT NOT NULL,
    operator_id TEXT NOT NULL,
    approved_by TEXT NOT NULL,
    captured_at REAL NOT NULL,
    recorded_at REAL NOT NULL,
    UNIQUE(gpu_uuid, evidence_sha256)
);

CREATE INDEX idx_gpu_sanitization_evidence_gpu
ON gpu_sanitization_evidence(gpu_uuid, recorded_at DESC);

CREATE TRIGGER gpu_sanitization_evidence_no_update
BEFORE UPDATE ON gpu_sanitization_evidence
BEGIN
    SELECT RAISE(ABORT, 'GPU sanitization evidence is append-only');
END;

CREATE TRIGGER gpu_sanitization_evidence_no_delete
BEFORE DELETE ON gpu_sanitization_evidence
BEGIN
    SELECT RAISE(ABORT, 'GPU sanitization evidence is append-only');
END;
