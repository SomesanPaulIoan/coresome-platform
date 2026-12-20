CREATE TABLE notification_settings (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    settings_json TEXT NOT NULL,
    version INTEGER NOT NULL DEFAULT 1 CHECK (version >= 1),
    synced_version INTEGER NOT NULL DEFAULT 0,
    last_sync_error TEXT,
    updated_at REAL NOT NULL,
    updated_by TEXT NOT NULL
);
