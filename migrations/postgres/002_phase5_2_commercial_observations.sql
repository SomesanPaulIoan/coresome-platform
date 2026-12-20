-- Sanitized commercial observations forwarded by the narrow commercial token.
-- The external monitor consumes them through the existing alerting lifecycle.

CREATE TABLE IF NOT EXISTS alert_commercial_observations (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    source TEXT NOT NULL,
    generated_at TEXT NOT NULL,
    received_at DOUBLE PRECISION NOT NULL,
    observations_json TEXT NOT NULL DEFAULT '[]'
);
