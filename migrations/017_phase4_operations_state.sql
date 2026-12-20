ALTER TABLE hosts
ADD COLUMN scheduling_enabled INTEGER NOT NULL DEFAULT 1
    CHECK (scheduling_enabled IN (0, 1));

ALTER TABLE hosts
ADD COLUMN operator_state TEXT NOT NULL DEFAULT 'NORMAL'
    CHECK (operator_state IN ('NORMAL', 'DRAINING', 'MAINTENANCE'));

ALTER TABLE hosts
ADD COLUMN operator_state_reason TEXT;

ALTER TABLE hosts
ADD COLUMN operator_state_changed_at REAL;

ALTER TABLE hosts
ADD COLUMN operator_state_changed_by TEXT;

ALTER TABLE gpus
ADD COLUMN operator_quarantine INTEGER NOT NULL DEFAULT 0
    CHECK (operator_quarantine IN (0, 1));

ALTER TABLE gpus
ADD COLUMN operator_quarantine_reason TEXT;

ALTER TABLE gpus
ADD COLUMN operator_quarantine_changed_at REAL;

ALTER TABLE gpus
ADD COLUMN operator_quarantine_changed_by TEXT;

ALTER TABLE gpus
ADD COLUMN sanitization_status TEXT NOT NULL DEFAULT 'qualified_unsanitized'
    CHECK (sanitization_status IN (
        'qualified_unsanitized',
        'sanitization_verified',
        'recovery_required',
        'unsupported',
        'quarantined'
    ));

ALTER TABLE gpus
ADD COLUMN sanitization_evidence TEXT;
