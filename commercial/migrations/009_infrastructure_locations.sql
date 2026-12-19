-- Customer-visible placement is a physical infrastructure location, separate
-- from the host identity and GPU UUIDs held by the scheduler.
CREATE TABLE infrastructure_locations (
    id TEXT PRIMARY KEY,
    display_name TEXT NOT NULL UNIQUE,
    country_code TEXT NOT NULL CHECK (length(country_code) = 2),
    active INTEGER NOT NULL DEFAULT 1 CHECK (active IN (0, 1)),
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL
);

CREATE TABLE host_locations (
    host_id TEXT PRIMARY KEY,
    location_id TEXT NOT NULL REFERENCES infrastructure_locations(id),
    updated_at REAL NOT NULL
);

CREATE INDEX idx_host_locations_location
ON host_locations(location_id, host_id);

INSERT INTO infrastructure_locations(
    id, display_name, country_code, active, created_at, updated_at
) VALUES
    (
        'loc_bistrita', 'Bistrița, Romania', 'RO', 1,
        strftime('%s', 'now'), strftime('%s', 'now')
    ),
    (
        'loc_nasaud', 'Năsăud, Romania', 'RO', 1,
        strftime('%s', 'now'), strftime('%s', 'now')
    );

INSERT INTO host_locations(host_id, location_id, updated_at) VALUES
    ('rig1', 'loc_bistrita', strftime('%s', 'now')),
    ('rig2', 'loc_bistrita', strftime('%s', 'now')),
    ('rig3', 'loc_bistrita', strftime('%s', 'now')),
    ('rig4', 'loc_nasaud', strftime('%s', 'now'));
