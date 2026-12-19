-- Promote the Phase 3C signed ComfyUI image and only the advanced model
-- combinations that passed exact live qualification. Pending catalog rows
-- remain pending and are not made deployable by manifest availability.

UPDATE templates
SET
    description = 'ComfyUI image studio with pinned Stable Diffusion 1.5, shared-cache Stable Diffusion XL Base 1.0, and reviewed text-to-image, image-to-image and upscaling workflows.',
    image = '100.106.202.56:9500/phase3b/comfyui@sha256:396d1cb7b9704a86fde1bd1f256fd528d59806be5c156f8c5f79713ef4b1c9dc',
    registry_digest = 'sha256:396d1cb7b9704a86fde1bd1f256fd528d59806be5c156f8c5f79713ef4b1c9dc',
    image_digest = NULL,
    template_version = 'phase3c',
    qualification_note = 'Signed Phase 3C ComfyUI image. SD1.5 text-to-image, image-to-image and upscale passed on RTX 4090; shared-cache SDXL 1024 px text-to-image and image-to-image passed on RTX 4080, RTX 4080 SUPER, RTX 4090, RTX 5080 (Rig 3) and RTX 5080 (Rig 4) with zero workspace weight copies.',
    application_summary = 'Create and transform images with a guided ComfyUI workspace backed by verified shared-cache SDXL or the qualified SD1.5 workflow.',
    model_options_json = '[{"id":"sd15","name":"Stable Diffusion 1.5","license":"CreativeML OpenRAIL-M","description":"Pinned 4.27 GB checkpoint for image generation, image-to-image and 2x upscaling."},{"id":"sdxl-base-1.0","name":"Stable Diffusion XL Base 1.0","license":"OpenRAIL++-1.0","description":"Verified 6.94 GB shared host cache at 1024 px, mounted read-only without consuming customer SSD quota."}]',
    updated_at = strftime('%s','now')
WHERE id = 'comfyui-image';

UPDATE templates
SET
    image = '100.106.202.56:9500/phase3b/comfyui@sha256:396d1cb7b9704a86fde1bd1f256fd528d59806be5c156f8c5f79713ef4b1c9dc',
    registry_digest = 'sha256:396d1cb7b9704a86fde1bd1f256fd528d59806be5c156f8c5f79713ef4b1c9dc',
    image_digest = NULL,
    template_version = 'phase3c',
    qualification_note = 'Signed Phase 3C ComfyUI image. Bounded Wan 2.1 text-to-video passed on RTX 4090 with verified WebM output, genuine GPU execution, exact cleanup and mining restoration.',
    updated_at = strftime('%s','now')
WHERE id = 'comfyui-video';

UPDATE template_qualifications
SET
    template_version = 'phase3c',
    registry_digest = 'sha256:396d1cb7b9704a86fde1bd1f256fd528d59806be5c156f8c5f79713ef4b1c9dc',
    image_digest = CASE
        WHEN host_id IN ('rig1', 'rig2')
            THEN 'sha256:396d1cb7b9704a86fde1bd1f256fd528d59806be5c156f8c5f79713ef4b1c9dc'
        ELSE 'sha256:aa6380398b3d52b67e7f1ae2c4e15bef4679c2e1235236f37edcb7e34a856750'
    END,
    evidence_json = json_set(
        COALESCE(NULLIF(evidence_json, ''), '{}'),
        '$.source', 'docs/PHASE_3C_REPORT.md',
        '$.image_release', 'phase3c-signed',
        '$.phase3c_workflows',
        CASE
            WHEN template_id = 'comfyui-image' THEN 'sd15,sdxl-base-1.0'
            ELSE 'wan21-t2v-1.3b'
        END
    ),
    validated_at = strftime('%s','now'),
    updated_at = strftime('%s','now')
WHERE template_id IN ('comfyui-image', 'comfyui-video');

UPDATE model_catalog
SET
    required_vram_gb = 12,
    recommended_vram_gb = 16,
    runtime_compatibility = 'ComfyUI native checkpoint; shared read-only host cache',
    benchmarks_json = '{"phase":"3C","text_to_image_seconds":"6.82-10.19","image_to_image_seconds":"2.65-3.17","peak_gpu_memory_mib":"7235-9786"}',
    qualification_state = 'qualified',
    qualification_json = '{"source":"docs/PHASE_3C_REPORT.md","evidence":["docs/evidence/phase3c-sdxl-rig1-4080.json","docs/evidence/phase3c-sdxl-rig1-4080-super.json","docs/evidence/phase3c-sdxl-rig2-4090.json","docs/evidence/phase3c-sdxl-rig3-5080.json","docs/evidence/phase3c-sdxl-rig4-5080.json"],"shared_cache_id":"sdxl-base-1.0","shared_checkpoint_readonly":true,"workspace_model_bytes":0,"scopes":["rig1 RTX 4080","rig1 RTX 4080 SUPER","rig2 RTX 4090","rig3 RTX 5080","rig4 RTX 5080"]}',
    updated_at = strftime('%s','now')
WHERE id = 'comfyui-image-sdxl-base-1.0';

UPDATE model_catalog
SET
    artifact_bytes = 15242788168,
    precision = 'BF16',
    required_vram_gb = 14,
    recommended_vram_gb = 16,
    supported_gpu_models_json = '["NVIDIA GeForce RTX 4080 SUPER"]',
    min_gpu_count = 2,
    max_gpu_count = 2,
    runtime_compatibility = 'vLLM 0.33.0; measured TP2 on two RTX 4080 SUPER GPUs with shared read-only cache',
    context_length = 2048,
    limits_json = '{"tested_context_length":2048,"model_max_context":32768,"tensor_parallel_size":2,"offline_cache":true,"api_authentication":"required"}',
    benchmarks_json = '{"phase":"3C","server_ready_seconds":53.05,"tokens_per_second":46.91,"peak_gpu_memory_mib":13990,"tensor_parallel_size":2}',
    qualification_state = 'qualified',
    qualification_json = '{"source":"docs/PHASE_3C_REPORT.md","evidence":"docs/evidence/phase3c-vllm-qwen7b-rig1-tp2.json","shared_cache_id":"qwen2.5-7b-instruct","shared_checkpoint_readonly":true,"workspace_weight_files":0,"unauthenticated_api_status":401,"scope":"rig1 2 x RTX 4080 SUPER"}',
    updated_at = strftime('%s','now')
WHERE id = 'vllm-qwen2.5-7b-instruct';

UPDATE model_catalog
SET
    artifact_bytes = 15238335532,
    precision = 'BF16',
    required_vram_gb = 20,
    recommended_vram_gb = 24,
    supported_gpu_models_json = '["NVIDIA GeForce RTX 4090"]',
    min_gpu_count = 1,
    max_gpu_count = 1,
    runtime_compatibility = 'vLLM 0.33.0; measured single-GPU serving on RTX 4090 with shared read-only cache',
    context_length = 2048,
    limits_json = '{"tested_context_length":2048,"model_max_context":32768,"tensor_parallel_size":1,"offline_cache":true,"api_authentication":"required"}',
    benchmarks_json = '{"phase":"3C","server_ready_seconds":49.05,"tokens_per_second":62.88,"peak_gpu_memory_mib":20928,"completion_tokens":256}',
    qualification_state = 'qualified',
    qualification_json = '{"source":"docs/PHASE_3C_REPORT.md","evidence":"docs/evidence/phase3c-vllm-deepseek-rig2.json","shared_cache_id":"deepseek-r1-distill-qwen-7b","shared_checkpoint_readonly":true,"workspace_weight_files":0,"unauthenticated_api_status":401,"scope":"rig2 RTX 4090"}',
    updated_at = strftime('%s','now')
WHERE id = 'vllm-deepseek-r1-distill-qwen-7b';
