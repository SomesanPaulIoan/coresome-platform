ALTER TABLE users
ADD COLUMN theme_preference TEXT NOT NULL DEFAULT 'system'
    CHECK (theme_preference IN ('light', 'dark', 'system'));

ALTER TABLE deployments
ADD COLUMN model_id TEXT;

ALTER TABLE deployments
ADD COLUMN model_snapshot_json TEXT NOT NULL DEFAULT '{}';

ALTER TABLE deployments
ADD COLUMN model_cache_id TEXT;

CREATE TABLE model_catalog (
    id TEXT PRIMARY KEY,
    template_id TEXT NOT NULL REFERENCES templates(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    family TEXT NOT NULL,
    version TEXT NOT NULL,
    workload TEXT NOT NULL,
    license TEXT NOT NULL,
    artifact_bytes INTEGER NOT NULL DEFAULT 0,
    precision TEXT NOT NULL,
    required_vram_gb INTEGER NOT NULL DEFAULT 0,
    recommended_vram_gb INTEGER NOT NULL DEFAULT 0,
    supported_gpu_models_json TEXT NOT NULL DEFAULT '[]',
    min_gpu_count INTEGER NOT NULL DEFAULT 1,
    max_gpu_count INTEGER NOT NULL DEFAULT 1,
    runtime_compatibility TEXT NOT NULL DEFAULT '',
    context_length INTEGER,
    limits_json TEXT NOT NULL DEFAULT '{}',
    benchmarks_json TEXT NOT NULL DEFAULT '{}',
    cache_id TEXT,
    qualification_state TEXT NOT NULL DEFAULT 'pending'
        CHECK (qualification_state IN ('qualified', 'pending', 'disabled')),
    qualification_json TEXT NOT NULL DEFAULT '{}',
    active INTEGER NOT NULL DEFAULT 1,
    sort_order INTEGER NOT NULL DEFAULT 100,
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL
);

CREATE INDEX idx_model_catalog_template
ON model_catalog(template_id, qualification_state, active, sort_order);

INSERT INTO model_catalog(
    id, template_id, name, family, version, workload, license,
    artifact_bytes, precision, required_vram_gb, recommended_vram_gb,
    supported_gpu_models_json, min_gpu_count, max_gpu_count,
    runtime_compatibility, context_length, limits_json, benchmarks_json,
    cache_id, qualification_state, qualification_json, active, sort_order,
    created_at, updated_at
) VALUES
(
    'comfyui-image-sd15', 'comfyui-image',
    'Stable Diffusion 1.5', 'Stable Diffusion', '1.5', 'image-generation',
    'CreativeML OpenRAIL-M', 4265146304, 'FP16', 8, 12,
    '["NVIDIA GeForce RTX 4080","NVIDIA GeForce RTX 4080 SUPER","NVIDIA GeForce RTX 4090","NVIDIA GeForce RTX 5080"]',
    1, 1, 'ComfyUI native checkpoint', NULL,
    '{"max_width":1024,"max_height":1024,"workflows":["text_to_image","image_to_image","upscale"]}',
    '{"phase":"3B","generation_seconds":"6.4-9.8","process_vram_mib":"352-526"}',
    NULL, 'qualified',
    '{"source":"docs/PHASE_3B_REPORT.md","hosts":["rig1","rig2","rig3","rig4"]}',
    1, 10, strftime('%s','now'), strftime('%s','now')
),
(
    'comfyui-image-sdxl-base-1.0', 'comfyui-image',
    'Stable Diffusion XL Base 1.0', 'Stable Diffusion XL', '1.0',
    'image-generation', 'OpenRAIL++-1.0', 6938078334, 'FP16', 12, 16,
    '["NVIDIA GeForce RTX 4080","NVIDIA GeForce RTX 4080 SUPER","NVIDIA GeForce RTX 4090","NVIDIA GeForce RTX 5080"]',
    1, 1, 'ComfyUI native checkpoint; shared read-only host cache', NULL,
    '{"min_width":512,"min_height":512,"max_width":1536,"max_height":1536,"workflows":["text_to_image","image_to_image"]}',
    '{"status":"pending-live-qualification","upstream":"stabilityai/stable-diffusion-xl-base-1.0"}',
    'sdxl-base-1.0', 'pending',
    '{"revision":"462165984030d82259a11f4367a4eed129e94a7b"}',
    1, 11, strftime('%s','now'), strftime('%s','now')
),
(
    'comfyui-image-flux-schnell', 'comfyui-image',
    'FLUX.1 schnell', 'FLUX', '1.0', 'image-generation', 'Apache-2.0',
    17236328572, 'FP8', 20, 24,
    '["NVIDIA GeForce RTX 4090"]', 1, 1,
    'ComfyUI native workflow; 24 GB single-GPU candidate', NULL,
    '{"status":"pending-workflow-qualification"}',
    '{"upstream":"black-forest-labs/FLUX.1-schnell","gated_upstream":true}',
    NULL, 'pending', '{}', 1, 12, strftime('%s','now'), strftime('%s','now')
),
(
    'comfyui-video-wan21-1.3b', 'comfyui-video',
    'Wan 2.1 T2V 1.3B', 'Wan', '2.1', 'text-to-video', 'Apache-2.0',
    9828025775, 'FP16 + FP8 text encoder', 12, 16,
    '["NVIDIA GeForce RTX 4080","NVIDIA GeForce RTX 4080 SUPER","NVIDIA GeForce RTX 4090","NVIDIA GeForce RTX 5080"]',
    1, 1, 'ComfyUI native Wan workflow', NULL,
    '{"max_width":832,"max_height":480,"frames":[9,17,25,33],"steps_max":40}',
    '{"phase":"3B","generation_seconds":"12.9-19.4","process_vram_mib":"9764-9938"}',
    NULL, 'qualified',
    '{"source":"docs/PHASE_3B_REPORT.md","hosts":["rig1","rig2","rig3","rig4"]}',
    1, 20, strftime('%s','now'), strftime('%s','now')
),
(
    'comfyui-video-wan22-ti2v-5b', 'comfyui-video',
    'Wan 2.2 TI2V 5B', 'Wan', '2.2', 'text-and-image-to-video', 'Apache-2.0',
    18000000000, 'FP16 + FP8 text encoder', 24, 32,
    '["NVIDIA GeForce RTX 4090"]', 1, 1,
    'ComfyUI native workflow; 24 GB single-GPU candidate', NULL,
    '{"status":"pending-vram-and-workflow-qualification"}',
    '{"upstream":"Wan-AI/Wan2.2-TI2V-5B"}',
    NULL, 'pending', '{}', 1, 21, strftime('%s','now'), strftime('%s','now')
),
(
    'ollama-qwen2.5-0.5b', 'ollama',
    'Qwen 2.5 0.5B', 'Qwen', '2.5', 'conversation', 'Apache-2.0',
    397827427, 'Q4 Q8 mixed Ollama distribution', 2, 8,
    '["NVIDIA GeForce RTX 4080","NVIDIA GeForce RTX 4080 SUPER","NVIDIA GeForce RTX 4090","NVIDIA GeForce RTX 5080"]',
    1, 1, 'Ollama v0.40.24', 32768,
    '{"guided_chat":true}',
    '{"phase":"3B","generated_tokens":"35-78","inference_seconds":"96.4-117.0","process_vram_mib":"730-1326"}',
    NULL, 'qualified',
    '{"source":"docs/PHASE_3B_REPORT.md","hosts":["rig1","rig2","rig3","rig4"]}',
    1, 30, strftime('%s','now'), strftime('%s','now')
),
(
    'ollama-qwen2.5-coder-7b', 'ollama',
    'Qwen 2.5 Coder 7B', 'Qwen', '2.5', 'coding', 'Apache-2.0',
    4700000000, 'Q4_K_M quantized', 8, 12,
    '["NVIDIA GeForce RTX 4080","NVIDIA GeForce RTX 4080 SUPER","NVIDIA GeForce RTX 4090","NVIDIA GeForce RTX 5080"]',
    1, 1, 'Ollama v0.40.24', 32768,
    '{"status":"pending-live-qualification","download":"customer-initiated"}',
    '{}', NULL, 'pending', '{}', 1, 31, strftime('%s','now'), strftime('%s','now')
),
(
    'vllm-qwen2.5-0.5b', 'vllm-cuda',
    'Qwen 2.5 0.5B Instruct', 'Qwen', '2.5', 'language-model-serving',
    'Apache-2.0', 999604126, 'BF16', 2, 8,
    '["NVIDIA GeForce RTX 4080","NVIDIA GeForce RTX 4080 SUPER","NVIDIA GeForce RTX 4090","NVIDIA GeForce RTX 5080"]',
    1, 2, 'vLLM 0.33 authenticated OpenAI-compatible API', 32768,
    '{"tensor_parallel_max":2}',
    '{"phase":"2B.2","warmed_tokens_per_second":"53.6-73.1"}',
    NULL, 'qualified',
    '{"source":"docs/PHASE_2B_2_REPORT.md","hosts":["rig1","rig2","rig3","rig4"]}',
    1, 40, strftime('%s','now'), strftime('%s','now')
),
(
    'vllm-qwen2.5-7b-instruct', 'vllm-cuda',
    'Qwen 2.5 7B Instruct', 'Qwen', '2.5', 'language-model-serving',
    'Apache-2.0', 15242788168, 'BF16', 16, 24,
    '["NVIDIA GeForce RTX 4090","NVIDIA GeForce RTX 5080"]', 1, 2,
    'vLLM 0.33; tensor parallel qualification required', 32768,
    '{"status":"pending-vllm-live-qualification"}',
    '{"upstream_revision":"a09a35458c702b33eeacc393d103063234e8bc28","pytorch_measured":"19.52 tokens/s on 2 x RTX 5080 BF16"}',
    'qwen2.5-7b-instruct', 'pending',
    '{"pytorch_only_evidence":true}', 1, 41, strftime('%s','now'), strftime('%s','now')
),
(
    'vllm-qwen2.5-coder-7b', 'vllm-cuda',
    'Qwen 2.5 Coder 7B', 'Qwen', '2.5', 'coding-model-serving',
    'Apache-2.0', 15242788143, 'BF16', 16, 24,
    '["NVIDIA GeForce RTX 4090","NVIDIA GeForce RTX 5080"]', 1, 2,
    'vLLM 0.33; tensor parallel qualification required', 32768,
    '{"status":"pending-live-qualification"}',
    '{"upstream_revision":"c03e6d358207e414f1eca0bb1891e29f1db0e242"}',
    'qwen2.5-coder-7b-instruct', 'pending', '{}', 1, 42,
    strftime('%s','now'), strftime('%s','now')
),
(
    'vllm-deepseek-r1-distill-qwen-7b', 'vllm-cuda',
    'DeepSeek R1 Distill Qwen 7B', 'DeepSeek R1 Distill', '7B', 'reasoning',
    'MIT', 15238335532, 'BF16', 16, 24,
    '["NVIDIA GeForce RTX 4090","NVIDIA GeForce RTX 5080"]', 1, 2,
    'vLLM 0.33; tensor parallel qualification required', 32768,
    '{"status":"pending-live-qualification"}',
    '{"upstream_revision":"916b56a44061fd5cd7d6a8fb632557ed4f724f60"}',
    'deepseek-r1-distill-qwen-7b', 'pending', '{}', 1, 43,
    strftime('%s','now'), strftime('%s','now')
),
(
    'vllm-qwen2.5-14b-instruct', 'vllm-cuda',
    'Qwen 2.5 14B Instruct', 'Qwen', '2.5', 'language-model-serving',
    'Apache-2.0', 30400000000, 'BF16', 32, 48,
    '["NVIDIA GeForce RTX 4090"]', 2, 4,
    'vLLM 0.33; pending multi-GPU qualification', 32768,
    '{"status":"pending-artifact-pin-vram-and-topology"}',
    '{"upstream":"Qwen/Qwen2.5-14B-Instruct"}', NULL, 'pending', '{}', 1, 44,
    strftime('%s','now'), strftime('%s','now')
),
(
    'vllm-qwen2.5-32b-instruct', 'vllm-cuda',
    'Qwen 2.5 32B Instruct', 'Qwen', '2.5', 'language-model-serving',
    'Apache-2.0', 65000000000, 'BF16', 72, 96,
    '["NVIDIA GeForce RTX 4090"]', 4, 5,
    'vLLM 0.33; pending 4-5 GPU qualification', 32768,
    '{"status":"pending-artifact-pin-vram-and-topology"}',
    '{"upstream":"Qwen/Qwen2.5-32B-Instruct"}', NULL, 'pending', '{}', 1, 45,
    strftime('%s','now'), strftime('%s','now')
),
(
    'vllm-qwen2.5-72b-instruct', 'vllm-cuda',
    'Qwen 2.5 72B Instruct', 'Qwen', '2.5', 'language-model-serving',
    'Apache-2.0', 145600000000, 'BF16 / quantized', 160, 192,
    '[]', 6, 6,
    'Not supported by current single-host fleet', 32768,
    '{"status":"disabled-no-qualified-fleet-topology"}',
    '{"upstream":"Qwen/Qwen2.5-72B-Instruct","note":"72B BF16 exceeds aggregate VRAM of the current five-4090 host; quantized serving is unqualified"}',
    NULL, 'disabled', '{}', 1, 46, strftime('%s','now'), strftime('%s','now')
),
(
    'vllm-mistral-small-3.2-24b', 'vllm-cuda',
    'Mistral Small 3.2 24B', 'Mistral', '3.2', 'multilingual-reasoning',
    'Apache-2.0', 48000000000, 'BF16', 56, 72,
    '["NVIDIA GeForce RTX 4090"]', 3, 4,
    'vLLM 0.33; pending multi-GPU qualification', 131072,
    '{"status":"pending-artifact-pin-and-live-qualification"}',
    '{"upstream":"mistralai/Mistral-Small-3.2-24B-Instruct-2506"}',
    NULL, 'pending', '{}', 1, 47, strftime('%s','now'), strftime('%s','now')
);
