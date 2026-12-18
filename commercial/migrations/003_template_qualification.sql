ALTER TABLE templates ADD COLUMN template_version TEXT NOT NULL DEFAULT 'phase1';
ALTER TABLE templates ADD COLUMN cuda_version TEXT;
ALTER TABLE templates ADD COLUMN image_digest TEXT;
ALTER TABLE templates ADD COLUMN catalog_tier TEXT NOT NULL DEFAULT 'internal';
ALTER TABLE templates ADD COLUMN capabilities_json TEXT NOT NULL DEFAULT '[]';

CREATE TABLE template_qualifications (
    id TEXT PRIMARY KEY,
    template_id TEXT NOT NULL REFERENCES templates(id) ON DELETE CASCADE,
    host_id TEXT NOT NULL,
    gpu_model TEXT NOT NULL,
    min_gpu_count INTEGER NOT NULL CHECK (min_gpu_count >= 1),
    max_gpu_count INTEGER NOT NULL CHECK (max_gpu_count >= min_gpu_count),
    driver_min TEXT NOT NULL,
    driver_max_exclusive TEXT NOT NULL,
    cuda_version TEXT NOT NULL,
    template_version TEXT NOT NULL,
    image_digest TEXT,
    allow_shared_pcie INTEGER NOT NULL DEFAULT 0,
    allow_shared_iommu INTEGER NOT NULL DEFAULT 0,
    min_vcpus INTEGER NOT NULL CHECK (min_vcpus >= 1),
    min_memory_mb INTEGER NOT NULL CHECK (min_memory_mb >= 512),
    min_storage_bytes INTEGER NOT NULL CHECK (min_storage_bytes >= 0),
    qualification_state TEXT NOT NULL
        CHECK (qualification_state IN (
            'pending', 'internal-qualified', 'production-qualified'
        )),
    evidence_json TEXT NOT NULL DEFAULT '{}',
    active INTEGER NOT NULL DEFAULT 1,
    validated_at REAL NOT NULL,
    updated_at REAL NOT NULL,
    UNIQUE(template_id, host_id, gpu_model, min_gpu_count, max_gpu_count)
);

CREATE INDEX idx_template_qualifications_lookup
ON template_qualifications(
    template_id, host_id, gpu_model, active
);

UPDATE templates
SET
    template_version = 'phase1',
    cuda_version = CASE id
        WHEN 'ubuntu-cuda' THEN '12.4.1'
        WHEN 'pytorch-cuda' THEN '12.8'
        WHEN 'jupyterlab' THEN '12.8'
        ELSE NULL
    END,
    catalog_tier = CASE id
        WHEN 'comfyui' THEN 'experimental'
        ELSE 'internal'
    END,
    capabilities_json = CASE id
        WHEN 'ubuntu-cuda' THEN
            '["ssh","cuda","python","virtualenv","git","compilers","build-tools"]'
        WHEN 'pytorch-cuda' THEN
            '["ssh","cuda","python","virtualenv","git","pytorch","scientific-python","llm-development"]'
        WHEN 'jupyterlab' THEN
            '["ssh","cuda","python","virtualenv","pytorch","jupyterlab","notebooks"]'
        WHEN 'vllm-cuda' THEN
            '["ssh","cuda","python","pytorch","vllm","openai-compatible-api"]'
        ELSE '[]'
    END;

UPDATE templates
SET image_digest =
    'sha256:532ac6c770d0c5fb12333dfc3e04094e58175ddeaaa6217a829246903c06a4d0'
WHERE id = 'vllm-cuda';

-- These scopes record the combinations that have actual Phase 1/2B evidence.
-- A model-level or global flag is deliberately not used: the owner's Rig 4
-- failure came from advertising RTX 5080 compatibility learned on Rig 3.
INSERT INTO template_qualifications(
    id, template_id, host_id, gpu_model, min_gpu_count, max_gpu_count,
    driver_min, driver_max_exclusive, cuda_version, template_version,
    image_digest, allow_shared_pcie, allow_shared_iommu,
    min_vcpus, min_memory_mb, min_storage_bytes,
    qualification_state, evidence_json, validated_at, updated_at
) VALUES
    (
        'qual-ubuntu-rig1-4080', 'ubuntu-cuda', 'rig1',
        'NVIDIA GeForce RTX 4080', 1, 2,
        '550.54.15', '581.0.0', '12.4.1', 'phase1', NULL, 1, 1,
        1, 512, 0, 'internal-qualified',
        '{"source":"docs/GPU_INVENTORY.md","tests":["single-gpu-cuda-probe","two-gpu-container"]}',
        strftime('%s','now'), strftime('%s','now')
    ),
    (
        'qual-ubuntu-rig1-4080-super', 'ubuntu-cuda', 'rig1',
        'NVIDIA GeForce RTX 4080 SUPER', 1, 2,
        '550.54.15', '581.0.0', '12.4.1', 'phase1', NULL, 1, 1,
        1, 512, 0, 'internal-qualified',
        '{"source":"docs/GPU_INVENTORY.md","tests":["single-gpu-cuda-probe","two-gpu-container"]}',
        strftime('%s','now'), strftime('%s','now')
    ),
    (
        'qual-ubuntu-rig2-4090', 'ubuntu-cuda', 'rig2',
        'NVIDIA GeForce RTX 4090', 1, 2,
        '550.54.15', '581.0.0', '12.4.1', 'phase1', NULL, 1, 1,
        1, 512, 0, 'internal-qualified',
        '{"source":"docs/GPU_INVENTORY.md","tests":["single-gpu-cuda-probe","two-gpu-container"]}',
        strftime('%s','now'), strftime('%s','now')
    ),
    (
        'qual-ubuntu-rig3-5080', 'ubuntu-cuda', 'rig3',
        'NVIDIA GeForce RTX 5080', 1, 2,
        '550.54.15', '581.0.0', '12.4.1', 'phase1', NULL, 1, 1,
        1, 512, 0, 'internal-qualified',
        '{"source":"docs/GPU_INVENTORY.md","tests":["single-gpu-cuda-probe","two-gpu-container"]}',
        strftime('%s','now'), strftime('%s','now')
    ),
    (
        'qual-ubuntu-rig4-5080', 'ubuntu-cuda', 'rig4',
        'NVIDIA GeForce RTX 5080', 1, 2,
        '550.54.15', '581.0.0', '12.4.1', 'phase1', NULL, 1, 1,
        1, 512, 0, 'internal-qualified',
        '{"source":"docs/GPU_INVENTORY.md","tests":["single-gpu-cuda-probe","two-gpu-container"]}',
        strftime('%s','now'), strftime('%s','now')
    ),
    (
        'qual-pytorch-rig2-4090', 'pytorch-cuda', 'rig2',
        'NVIDIA GeForce RTX 4090', 1, 4,
        '580.178.04', '581.0.0', '12.8', 'phase1', NULL, 1, 1,
        8, 24576, 20*1024*1024*1024, 'internal-qualified',
        '{"source":"docs/GPU_INVENTORY.md","tests":["single-gpu","four-gpu","nccl-all-reduce","ddp","mining-preservation"],"max_tested_gpu_count":4}',
        strftime('%s','now'), strftime('%s','now')
    ),
    (
        'qual-pytorch-rig3-5080', 'pytorch-cuda', 'rig3',
        'NVIDIA GeForce RTX 5080', 1, 2,
        '580.178.04', '581.0.0', '12.8', 'phase1', NULL, 1, 1,
        8, 16384, 20*1024*1024*1024, 'internal-qualified',
        '{"source":"docs/GPU_INVENTORY.md","tests":["single-gpu","two-gpu-shared-pcie","nccl-all-reduce","mining-preservation"],"max_tested_gpu_count":2}',
        strftime('%s','now'), strftime('%s','now')
    ),
    (
        'qual-jupyter-rig2-4090', 'jupyterlab', 'rig2',
        'NVIDIA GeForce RTX 4090', 1, 1,
        '580.178.04', '581.0.0', '12.8', 'phase1', NULL, 0, 0,
        8, 24576, 20*1024*1024*1024, 'internal-qualified',
        '{"source":"docs/PHASE_2B_REPORT.md","tests":["jupyter-start","pytorch-cuda"],"browser_ingress":false}',
        strftime('%s','now'), strftime('%s','now')
    ),
    (
        'qual-vllm-rig2-4090', 'vllm-cuda', 'rig2',
        'NVIDIA GeForce RTX 4090', 1, 2,
        '580.178.04', '581.0.0', '13.0', 'phase1',
        'sha256:532ac6c770d0c5fb12333dfc3e04094e58175ddeaaa6217a829246903c06a4d0',
        1, 1, 8, 24576, 20*1024*1024*1024, 'internal-qualified',
        '{"source":"docs/PHASE_2A_1_REPORT.md","tests":["single-gpu-generation","tensor-parallel-2-generation"],"upstream_image":"vllm/vllm-openai:v0.33.0"}',
        strftime('%s','now'), strftime('%s','now')
    );

ALTER TABLE deployments ADD COLUMN template_version TEXT NOT NULL DEFAULT 'phase1';
ALTER TABLE deployments ADD COLUMN image_digest TEXT;
ALTER TABLE deployments ADD COLUMN qualification_json TEXT NOT NULL DEFAULT '{}';
