CREATE TABLE alert_notification_settings (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    settings_json TEXT NOT NULL,
    version INTEGER NOT NULL DEFAULT 1 CHECK (version >= 1),
    updated_at REAL NOT NULL,
    updated_by TEXT NOT NULL
);

CREATE TABLE alert_test_requests (
    id TEXT PRIMARY KEY,
    status TEXT NOT NULL DEFAULT 'queued'
        CHECK (status IN ('queued', 'delivered', 'failed', 'pending_credentials')),
    requested_by TEXT NOT NULL,
    requested_at REAL NOT NULL,
    processed_at REAL,
    result_json TEXT NOT NULL DEFAULT '{}'
);

CREATE INDEX idx_alert_test_requests_status_time
ON alert_test_requests(status, requested_at DESC);

CREATE TABLE alert_external_reports (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    host_id TEXT NOT NULL,
    generated_at TEXT NOT NULL,
    received_at REAL NOT NULL,
    report_json TEXT NOT NULL
);
