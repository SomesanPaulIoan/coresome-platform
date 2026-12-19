ALTER TABLE standard_package_policy
ADD COLUMN min_vcpus_per_gpu INTEGER NOT NULL DEFAULT 2
    CHECK (min_vcpus_per_gpu >= 1 AND min_vcpus_per_gpu <= 64);

ALTER TABLE standard_package_policy
ADD COLUMN min_memory_gib_per_gpu INTEGER NOT NULL DEFAULT 8
    CHECK (min_memory_gib_per_gpu >= 1 AND min_memory_gib_per_gpu <= 1024);

ALTER TABLE standard_package_policy
ADD COLUMN max_gpus_per_allocation INTEGER NOT NULL DEFAULT 64
    CHECK (max_gpus_per_allocation >= 1 AND max_gpus_per_allocation <= 256);
