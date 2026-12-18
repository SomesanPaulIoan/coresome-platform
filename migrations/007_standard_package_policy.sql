CREATE TABLE standard_package_policy (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    vcpus_per_gpu INTEGER NOT NULL DEFAULT 8
        CHECK (vcpus_per_gpu >= 1 AND vcpus_per_gpu <= 64),
    ram_ratio_to_nominal_vram REAL NOT NULL DEFAULT 1.0
        CHECK (ram_ratio_to_nominal_vram >= 1.0),
    included_storage_gib_per_gpu INTEGER NOT NULL DEFAULT 20
        CHECK (included_storage_gib_per_gpu >= 0 AND included_storage_gib_per_gpu <= 1024),
    policy_version INTEGER NOT NULL DEFAULT 1,
    updated_at REAL NOT NULL,
    updated_by TEXT
);

INSERT INTO standard_package_policy(
    id, vcpus_per_gpu, ram_ratio_to_nominal_vram,
    included_storage_gib_per_gpu, policy_version, updated_at
) VALUES (
    1, 8, 1.0, 20, 1, strftime('%s','now')
);
