ALTER TABLE standard_package_policy
ADD COLUMN min_vcpus_per_gpu INTEGER NOT NULL DEFAULT 2
    CHECK (min_vcpus_per_gpu >= 1 AND min_vcpus_per_gpu <= 64);

ALTER TABLE standard_package_policy
ADD COLUMN min_memory_gib_per_gpu INTEGER NOT NULL DEFAULT 8
    CHECK (min_memory_gib_per_gpu >= 1 AND min_memory_gib_per_gpu <= 1024);

ALTER TABLE standard_package_policy
ADD COLUMN max_gpus_per_allocation INTEGER NOT NULL DEFAULT 64
    CHECK (max_gpus_per_allocation >= 1 AND max_gpus_per_allocation <= 256);

-- Legacy max_gpu_count retains its historical CHECK <= 6. New and expanded
-- templates can store the real dynamic limit here without a hard-coded cap.
ALTER TABLE templates
ADD COLUMN max_gpu_count_dynamic INTEGER NOT NULL DEFAULT 0;

UPDATE templates
SET max_gpu_count_dynamic = max_gpu_count
WHERE max_gpu_count_dynamic = 0;

-- Generic Ubuntu is qualified for independent per-GPU CUDA across every
-- qualified GPU count the physical host exposes. Workload-specific templates
-- keep their separately measured topology and parallelization limits.
UPDATE templates
SET max_gpu_count_dynamic = 64
WHERE id = 'ubuntu-cuda';

UPDATE template_qualifications
SET max_gpu_count = 5
WHERE template_id = 'ubuntu-cuda'
  AND host_id = 'rig2'
  AND gpu_model = 'NVIDIA GeForce RTX 4090';

UPDATE template_qualifications
SET max_gpu_count = 6
WHERE template_id = 'ubuntu-cuda'
  AND host_id = 'rig3'
  AND gpu_model = 'NVIDIA GeForce RTX 5080';

UPDATE template_qualifications
SET max_gpu_count = 5
WHERE template_id = 'ubuntu-cuda'
  AND host_id = 'rig4'
  AND gpu_model = 'NVIDIA GeForce RTX 5080';

ALTER TABLE offers
ADD COLUMN pricing_mode TEXT NOT NULL DEFAULT 'single_model'
    CHECK (pricing_mode IN ('single_model', 'mixed_rates'));

ALTER TABLE offers
ADD COLUMN gpu_models_json TEXT NOT NULL DEFAULT '[]';

-- Rig 1 contains one RTX 4080 and three RTX 4080 SUPER GPUs. Generic Ubuntu
-- can independently expose all four with exact per-GPU pricing and driver
-- compatibility. Application runtimes keep their separate model/topology rules.
INSERT INTO offers(
    public_id, host_id, model, nominal_vram_mb,
    created_at, updated_at, active, pricing_mode, gpu_models_json
) VALUES (
    'off_mixed_rig1', 'rig1', 'Mixed NVIDIA GPUs', 16384,
    strftime('%s','now'), strftime('%s','now'), 1, 'mixed_rates',
    '["NVIDIA GeForce RTX 4080","NVIDIA GeForce RTX 4080 SUPER"]'
);

INSERT INTO template_qualifications(
    id, template_id, host_id, gpu_model, min_gpu_count, max_gpu_count,
    driver_min, driver_max_exclusive, cuda_version, template_version,
    image_digest, allow_shared_pcie, allow_shared_iommu, min_vcpus,
    min_memory_mb, min_storage_bytes, qualification_state, evidence_json,
    active, validated_at, updated_at, signature_required, sbom_required,
    registry_digest, require_same_numa
)
SELECT
    'qual-ubuntu-rig1-mixed', template_id, host_id, '__MIXED__', 1, 4,
    driver_min, driver_max_exclusive, cuda_version, template_version,
    image_digest, allow_shared_pcie, allow_shared_iommu, min_vcpus,
    min_memory_mb, min_storage_bytes, qualification_state,
    '{"source":"Phase 3C full-fleet qualification","mode":"independent-cuda","models":["NVIDIA GeForce RTX 4080","NVIDIA GeForce RTX 4080 SUPER"]}',
    active, validated_at, updated_at, signature_required, sbom_required,
    registry_digest, 0
FROM template_qualifications
WHERE id = 'qual-ubuntu-rig1-4080-super-p3b'
   OR (
       template_id = 'ubuntu-cuda'
       AND host_id = 'rig1'
       AND gpu_model = 'NVIDIA GeForce RTX 4080 SUPER'
   )
ORDER BY active DESC, validated_at DESC
LIMIT 1;
