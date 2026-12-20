ALTER TABLE users
ADD COLUMN mfa_secret TEXT;

ALTER TABLE users
ADD COLUMN mfa_pending_secret TEXT;

ALTER TABLE users
ADD COLUMN mfa_pending_created_at REAL;

ALTER TABLE users
ADD COLUMN mfa_enrolled_at REAL;

ALTER TABLE users
ADD COLUMN mfa_last_used_step INTEGER;

CREATE TABLE mfa_recovery_codes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    code_hash TEXT NOT NULL UNIQUE,
    created_at REAL NOT NULL,
    used_at REAL
);

CREATE INDEX idx_mfa_recovery_codes_user
ON mfa_recovery_codes(user_id, used_at);
