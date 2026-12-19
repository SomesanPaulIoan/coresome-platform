-- Exact, measured model qualification configurations. A model catalog row is
-- descriptive metadata; deployability is decided only by an active qualified
-- row in this table matching the selected host, GPU model, GPU count,
-- runtime template, precision and maximum context.

ALTER TABLE deployments
ADD COLUMN model_cache_ids_json TEXT NOT NULL DEFAULT '[]';

CREATE TABLE model_configurations (
    id TEXT PRIMARY KEY,
    model_id TEXT NOT NULL REFERENCES model_catalog(id) ON DELETE CASCADE,
    template_id TEXT NOT NULL REFERENCES templates(id),
    host_id TEXT NOT NULL,
    gpu_model TEXT NOT NULL,
    gpu_count INTEGER NOT NULL CHECK (gpu_count >= 1),
    parallelism TEXT NOT NULL
        CHECK (parallelism IN ('single', 'tensor_parallel', 'pipeline_parallel', 'data_parallel', 'comfyui')),
    parallel_size INTEGER NOT NULL CHECK (parallel_size >= 1),
    precision TEXT NOT NULL,
    context_length INTEGER,
    max_model_len INTEGER,
    runtime_version TEXT NOT NULL,
    cache_ids_json TEXT NOT NULL DEFAULT '[]',
    minimum_vcpus INTEGER,
    minimum_memory_mb INTEGER,
    recommended_vcpus INTEGER,
    recommended_memory_mb INTEGER,
    default_storage_gb INTEGER NOT NULL DEFAULT 20 CHECK (default_storage_gb >= 20),
    limits_json TEXT NOT NULL DEFAULT '{}',
    benchmarks_json TEXT NOT NULL DEFAULT '{}',
    qualification_state TEXT NOT NULL DEFAULT 'pending'
        CHECK (qualification_state IN ('qualified', 'pending', 'disabled')),
    qualification_json TEXT NOT NULL DEFAULT '{}',
    active INTEGER NOT NULL DEFAULT 1,
    sort_order INTEGER NOT NULL DEFAULT 100,
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL,
    UNIQUE(
        model_id, template_id, host_id, gpu_model, gpu_count,
        parallelism, precision, max_model_len, runtime_version
    )
);

CREATE INDEX idx_model_configurations_lookup
ON model_configurations(
    model_id, qualification_state, active, host_id, gpu_model, gpu_count
);

CREATE INDEX idx_model_configurations_template
ON model_configurations(template_id, qualification_state, active);
