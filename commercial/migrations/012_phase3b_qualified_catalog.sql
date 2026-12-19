-- Add the signed Phase 3B application images and exact per-host scopes.
-- Local image IDs differ between containerd (Rigs 1-2) and overlay2
-- (Rigs 3-4), while the signed registry manifest digest is shared.

UPDATE templates
SET application_featured = 0, updated_at = strftime('%s','now')
WHERE id IN ('pytorch-cuda', 'vllm-cuda');

INSERT INTO templates(
    id, name, description, image, runtime_profile, qualification,
    qualified_hosts_json, min_gpu_count, max_gpu_count, qualification_note,
    active, created_at, updated_at, template_version, cuda_version,
    image_digest, catalog_tier, capabilities_json, supply_chain_state,
    registry_digest, application_category, application_summary,
    application_action_label, application_browser_mode, application_kind,
    application_port, application_health_path, model_options_json,
    application_order, application_featured, application_min_vram_gb,
    application_recommended_vram_gb
) VALUES
(
    'comfyui-image', 'ComfyUI — Image Generation',
    'ComfyUI image-generation workspace backed by pinned Stable Diffusion 1.5, with reviewed text-to-image, image-to-image and upscaling workflows.',
    '100.106.202.56:9500/phase3b/comfyui@sha256:f299db4b504433b4ebb4d4a703f6b251b561d5afb7402fb00bfde477738ec792',
    'v3', 'internal-qualified', '["rig1","rig2","rig3","rig4"]',
    1, 1,
    'Signed Phase 3B ComfyUI image. One-GPU image workflows qualified separately on every marketed GPU family; model downloads, generation, input/output handling, GPU execution and miner preservation verified.',
    1, strftime('%s','now'), strftime('%s','now'), 'phase3b', '12.8',
    NULL, 'internal',
    '["ssh","cuda","python","pip","virtualenv","pytorch","comfyui","image-generation","image-to-image","upscaling","model-download","application-proxy"]',
    'signed-internal',
    'sha256:f299db4b504433b4ebb4d4a703f6b251b561d5afb7402fb00bfde477738ec792',
    'image_video',
    'Generate and transform images with a guided ComfyUI workspace in your browser. No ComfyUI setup or SSH session is required.',
    'Open ComfyUI', 'guided', 'comfyui', 8188, '/system_stats',
    '[{"id":"sd15","name":"Stable Diffusion 1.5","license":"CreativeML OpenRAIL-M","description":"Pinned 4.27 GB checkpoint for image generation, image-to-image and 2x upscaling."}]',
    10, 1, 8, 12
),
(
    'comfyui-video', 'ComfyUI — Video Generation',
    'ComfyUI video-generation workspace using the pinned Wan 2.1 T2V 1.3B model and a bounded native text-to-video workflow.',
    '100.106.202.56:9500/phase3b/comfyui@sha256:f299db4b504433b4ebb4d4a703f6b251b561d5afb7402fb00bfde477738ec792',
    'v3', 'internal-qualified', '["rig1","rig2","rig3","rig4"]',
    1, 1,
    'Signed Phase 3B ComfyUI image. Bounded Wan 2.1 text-to-video qualified separately on every marketed GPU family, including model integrity, WebM output, GPU memory evidence and cleanup.',
    1, strftime('%s','now'), strftime('%s','now'), 'phase3b', '12.8',
    NULL, 'internal',
    '["ssh","cuda","python","pip","virtualenv","pytorch","comfyui","video-generation","model-download","application-proxy"]',
    'signed-internal',
    'sha256:f299db4b504433b4ebb4d4a703f6b251b561d5afb7402fb00bfde477738ec792',
    'image_video',
    'Create short videos with ComfyUI and a qualified Wan 2.1 workflow. Models stay in the encrypted instance workspace.',
    'Open ComfyUI', 'guided', 'comfyui', 8188, '/system_stats',
    '[{"id":"wan21-t2v-1.3b","name":"Wan 2.1 T2V 1.3B","license":"Apache-2.0","description":"Pinned 9.83 GB model package for bounded 9–25 frame text-to-video clips."}]',
    11, 1, 12, 16
),
(
    'ollama', 'Ollama',
    'Loopback-only Ollama v0.40.24 runtime with a guided browser chat and API workflow for the qualified Qwen 2.5 0.5B model.',
    '100.106.202.56:9500/phase3b/ollama@sha256:2146e395126c088b8be21a8522828ec3c21a31cd737b7bc4e5d38e27ef55b8fc',
    'v3', 'internal-qualified', '["rig1","rig2","rig3","rig4"]',
    1, 1,
    'Signed Phase 3B Ollama image. Qwen 2.5 0.5B download, CUDA inference, browser chat, loopback API, cleanup and miner preservation qualified separately on every marketed GPU family.',
    1, strftime('%s','now'), strftime('%s','now'), 'phase3b', '12.8.1',
    NULL, 'internal',
    '["ssh","cuda","python","pip","virtualenv","ollama","local-inference","model-download","application-proxy"]',
    'signed-internal',
    'sha256:2146e395126c088b8be21a8522828ec3c21a31cd737b7bc4e5d38e27ef55b8fc',
    'language_models',
    'Download a qualified language model and run local GPU inference in a private browser workspace or through the loopback API.',
    'Open Ollama', 'guided', 'ollama', 11434, '/api/version',
    '[{"id":"qwen2.5:0.5b","name":"Qwen 2.5 0.5B","license":"Apache-2.0","description":"Small 0.5B instruct model for fast local responses."}]',
    20, 1, 2, 8
);

INSERT INTO template_qualifications(
    id, template_id, host_id, gpu_model, min_gpu_count, max_gpu_count,
    driver_min, driver_max_exclusive, cuda_version, template_version,
    image_digest, allow_shared_pcie, allow_shared_iommu, min_vcpus,
    min_memory_mb, min_storage_bytes, qualification_state, evidence_json,
    active, validated_at, updated_at, signature_required, sbom_required,
    registry_digest, require_same_numa
) VALUES
-- ComfyUI image generation
('qual-comfyui-image-rig1-4080-p3b', 'comfyui-image', 'rig1', 'NVIDIA GeForce RTX 4080', 1, 1, '580.178.04', '581.0.0', '12.8', 'phase3b', 'sha256:f299db4b504433b4ebb4d4a703f6b251b561d5afb7402fb00bfde477738ec792', 1, 1, 8, 16384, 21474836480, 'internal-qualified', '{"source":"docs/PHASE_3B_REPORT.md","workflow":"sd15","tests":["browser-only-deploy","model-sha256","text-to-image","image-to-image","upscale","output-download","gpu-process","miner-preservation"]}', 1, strftime('%s','now'), strftime('%s','now'), 1, 1, 'sha256:f299db4b504433b4ebb4d4a703f6b251b561d5afb7402fb00bfde477738ec792', 0),
('qual-comfyui-image-rig1-4080-super-p3b', 'comfyui-image', 'rig1', 'NVIDIA GeForce RTX 4080 SUPER', 1, 1, '580.178.04', '581.0.0', '12.8', 'phase3b', 'sha256:f299db4b504433b4ebb4d4a703f6b251b561d5afb7402fb00bfde477738ec792', 1, 1, 8, 16384, 21474836480, 'internal-qualified', '{"source":"docs/PHASE_3B_REPORT.md","workflow":"sd15","tests":["browser-only-deploy","model-sha256","text-to-image","image-to-image","upscale","output-download","gpu-process","miner-preservation"]}', 1, strftime('%s','now'), strftime('%s','now'), 1, 1, 'sha256:f299db4b504433b4ebb4d4a703f6b251b561d5afb7402fb00bfde477738ec792', 0),
('qual-comfyui-image-rig2-4090-p3b', 'comfyui-image', 'rig2', 'NVIDIA GeForce RTX 4090', 1, 1, '580.178.04', '581.0.0', '12.8', 'phase3b', 'sha256:f299db4b504433b4ebb4d4a703f6b251b561d5afb7402fb00bfde477738ec792', 1, 1, 8, 24576, 21474836480, 'internal-qualified', '{"source":"docs/PHASE_3B_REPORT.md","workflow":"sd15","tests":["browser-only-deploy","model-sha256","text-to-image","image-to-image","upscale","output-download","gpu-process","miner-preservation"]}', 1, strftime('%s','now'), strftime('%s','now'), 1, 1, 'sha256:f299db4b504433b4ebb4d4a703f6b251b561d5afb7402fb00bfde477738ec792', 0),
('qual-comfyui-image-rig3-5080-p3b', 'comfyui-image', 'rig3', 'NVIDIA GeForce RTX 5080', 1, 1, '580.178.04', '581.0.0', '12.8', 'phase3b', 'sha256:7e6b9098cfd5bba0f57df7d9af089e5e7c2a22dae6da7ab000eee3d6c3aabf65', 1, 1, 8, 16384, 21474836480, 'internal-qualified', '{"source":"docs/PHASE_3B_REPORT.md","workflow":"sd15","tests":["browser-only-deploy","model-sha256","text-to-image","image-to-image","upscale","output-download","gpu-process","miner-preservation"]}', 1, strftime('%s','now'), strftime('%s','now'), 1, 1, 'sha256:f299db4b504433b4ebb4d4a703f6b251b561d5afb7402fb00bfde477738ec792', 1),
('qual-comfyui-image-rig4-5080-p3b', 'comfyui-image', 'rig4', 'NVIDIA GeForce RTX 5080', 1, 1, '580.196.07', '581.0.0', '12.8', 'phase3b', 'sha256:7e6b9098cfd5bba0f57df7d9af089e5e7c2a22dae6da7ab000eee3d6c3aabf65', 1, 1, 8, 16384, 21474836480, 'internal-qualified', '{"source":"docs/PHASE_3B_REPORT.md","workflow":"sd15","tests":["browser-only-deploy","model-sha256","text-to-image","image-to-image","upscale","output-download","gpu-process","miner-preservation"]}', 1, strftime('%s','now'), strftime('%s','now'), 1, 1, 'sha256:f299db4b504433b4ebb4d4a703f6b251b561d5afb7402fb00bfde477738ec792', 1),
-- ComfyUI video generation
('qual-comfyui-video-rig1-4080-p3b', 'comfyui-video', 'rig1', 'NVIDIA GeForce RTX 4080', 1, 1, '580.178.04', '581.0.0', '12.8', 'phase3b', 'sha256:f299db4b504433b4ebb4d4a703f6b251b561d5afb7402fb00bfde477738ec792', 1, 1, 8, 16384, 21474836480, 'internal-qualified', '{"source":"docs/PHASE_3B_REPORT.md","workflow":"wan21-t2v-1.3b","tests":["browser-only-deploy","model-sha256","text-to-video","webm-download","gpu-process","miner-preservation"]}', 1, strftime('%s','now'), strftime('%s','now'), 1, 1, 'sha256:f299db4b504433b4ebb4d4a703f6b251b561d5afb7402fb00bfde477738ec792', 0),
('qual-comfyui-video-rig1-4080-super-p3b', 'comfyui-video', 'rig1', 'NVIDIA GeForce RTX 4080 SUPER', 1, 1, '580.178.04', '581.0.0', '12.8', 'phase3b', 'sha256:f299db4b504433b4ebb4d4a703f6b251b561d5afb7402fb00bfde477738ec792', 1, 1, 8, 16384, 21474836480, 'internal-qualified', '{"source":"docs/PHASE_3B_REPORT.md","workflow":"wan21-t2v-1.3b","tests":["browser-only-deploy","model-sha256","text-to-video","webm-download","gpu-process","miner-preservation"]}', 1, strftime('%s','now'), strftime('%s','now'), 1, 1, 'sha256:f299db4b504433b4ebb4d4a703f6b251b561d5afb7402fb00bfde477738ec792', 0),
('qual-comfyui-video-rig2-4090-p3b', 'comfyui-video', 'rig2', 'NVIDIA GeForce RTX 4090', 1, 1, '580.178.04', '581.0.0', '12.8', 'phase3b', 'sha256:f299db4b504433b4ebb4d4a703f6b251b561d5afb7402fb00bfde477738ec792', 1, 1, 8, 24576, 21474836480, 'internal-qualified', '{"source":"docs/PHASE_3B_REPORT.md","workflow":"wan21-t2v-1.3b","tests":["browser-only-deploy","model-sha256","text-to-video","webm-download","gpu-process","miner-preservation"]}', 1, strftime('%s','now'), strftime('%s','now'), 1, 1, 'sha256:f299db4b504433b4ebb4d4a703f6b251b561d5afb7402fb00bfde477738ec792', 0),
('qual-comfyui-video-rig3-5080-p3b', 'comfyui-video', 'rig3', 'NVIDIA GeForce RTX 5080', 1, 1, '580.178.04', '581.0.0', '12.8', 'phase3b', 'sha256:7e6b9098cfd5bba0f57df7d9af089e5e7c2a22dae6da7ab000eee3d6c3aabf65', 1, 1, 8, 16384, 21474836480, 'internal-qualified', '{"source":"docs/PHASE_3B_REPORT.md","workflow":"wan21-t2v-1.3b","tests":["browser-only-deploy","model-sha256","text-to-video","webm-download","gpu-process","miner-preservation"]}', 1, strftime('%s','now'), strftime('%s','now'), 1, 1, 'sha256:f299db4b504433b4ebb4d4a703f6b251b561d5afb7402fb00bfde477738ec792', 1),
('qual-comfyui-video-rig4-5080-p3b', 'comfyui-video', 'rig4', 'NVIDIA GeForce RTX 5080', 1, 1, '580.196.07', '581.0.0', '12.8', 'phase3b', 'sha256:7e6b9098cfd5bba0f57df7d9af089e5e7c2a22dae6da7ab000eee3d6c3aabf65', 1, 1, 8, 16384, 21474836480, 'internal-qualified', '{"source":"docs/PHASE_3B_REPORT.md","workflow":"wan21-t2v-1.3b","tests":["browser-only-deploy","model-sha256","text-to-video","webm-download","gpu-process","miner-preservation"]}', 1, strftime('%s','now'), strftime('%s','now'), 1, 1, 'sha256:f299db4b504433b4ebb4d4a703f6b251b561d5afb7402fb00bfde477738ec792', 1),
-- Ollama local inference
('qual-ollama-rig1-4080-p3b', 'ollama', 'rig1', 'NVIDIA GeForce RTX 4080', 1, 1, '580.178.04', '581.0.0', '12.8.1', 'phase3b', 'sha256:2146e395126c088b8be21a8522828ec3c21a31cd737b7bc4e5d38e27ef55b8fc', 1, 1, 8, 16384, 21474836480, 'internal-qualified', '{"source":"docs/PHASE_3B_REPORT.md","workflow":"qwen2.5:0.5b","tests":["browser-only-deploy","model-pull","browser-chat","loopback-api","cuda-process","miner-preservation"]}', 1, strftime('%s','now'), strftime('%s','now'), 1, 1, 'sha256:2146e395126c088b8be21a8522828ec3c21a31cd737b7bc4e5d38e27ef55b8fc', 0),
('qual-ollama-rig1-4080-super-p3b', 'ollama', 'rig1', 'NVIDIA GeForce RTX 4080 SUPER', 1, 1, '580.178.04', '581.0.0', '12.8.1', 'phase3b', 'sha256:2146e395126c088b8be21a8522828ec3c21a31cd737b7bc4e5d38e27ef55b8fc', 1, 1, 8, 16384, 21474836480, 'internal-qualified', '{"source":"docs/PHASE_3B_REPORT.md","workflow":"qwen2.5:0.5b","tests":["browser-only-deploy","model-pull","browser-chat","loopback-api","cuda-process","miner-preservation"]}', 1, strftime('%s','now'), strftime('%s','now'), 1, 1, 'sha256:2146e395126c088b8be21a8522828ec3c21a31cd737b7bc4e5d38e27ef55b8fc', 0),
('qual-ollama-rig2-4090-p3b', 'ollama', 'rig2', 'NVIDIA GeForce RTX 4090', 1, 1, '580.178.04', '581.0.0', '12.8.1', 'phase3b', 'sha256:2146e395126c088b8be21a8522828ec3c21a31cd737b7bc4e5d38e27ef55b8fc', 1, 1, 8, 24576, 21474836480, 'internal-qualified', '{"source":"docs/PHASE_3B_REPORT.md","workflow":"qwen2.5:0.5b","tests":["browser-only-deploy","model-pull","browser-chat","loopback-api","cuda-process","miner-preservation"]}', 1, strftime('%s','now'), strftime('%s','now'), 1, 1, 'sha256:2146e395126c088b8be21a8522828ec3c21a31cd737b7bc4e5d38e27ef55b8fc', 0),
('qual-ollama-rig3-5080-p3b', 'ollama', 'rig3', 'NVIDIA GeForce RTX 5080', 1, 1, '580.178.04', '581.0.0', '12.8.1', 'phase3b', 'sha256:d8f4e6908cdc7ca692a6dff1417d87d88a343e133a3097cdcca7660558b6f547', 1, 1, 8, 16384, 21474836480, 'internal-qualified', '{"source":"docs/PHASE_3B_REPORT.md","workflow":"qwen2.5:0.5b","tests":["browser-only-deploy","model-pull","browser-chat","loopback-api","cuda-process","miner-preservation"]}', 1, strftime('%s','now'), strftime('%s','now'), 1, 1, 'sha256:2146e395126c088b8be21a8522828ec3c21a31cd737b7bc4e5d38e27ef55b8fc', 1),
('qual-ollama-rig4-5080-p3b', 'ollama', 'rig4', 'NVIDIA GeForce RTX 5080', 1, 1, '580.196.07', '581.0.0', '12.8.1', 'phase3b', 'sha256:d8f4e6908cdc7ca692a6dff1417d87d88a343e133a3097cdcca7660558b6f547', 1, 1, 8, 16384, 21474836480, 'internal-qualified', '{"source":"docs/PHASE_3B_REPORT.md","workflow":"qwen2.5:0.5b","tests":["browser-only-deploy","model-pull","browser-chat","loopback-api","cuda-process","miner-preservation"]}', 1, strftime('%s','now'), strftime('%s','now'), 1, 1, 'sha256:2146e395126c088b8be21a8522828ec3c21a31cd737b7bc4e5d38e27ef55b8fc', 1);
