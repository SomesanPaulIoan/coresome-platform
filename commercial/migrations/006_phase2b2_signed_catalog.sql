-- Promote the signed, live-qualified Phase 2B.2 developer images.
-- Existing Phase 1 images and qualification rows remain available for
-- rollback through the commercial database snapshot.

UPDATE templates
SET
    name = 'Ubuntu + CUDA',
    description = 'Ubuntu 24.04 CUDA 12.8.1 developer environment with Python 3.12, pip, venv, compilers, Git/LFS and hardened SSH access.',
    image = '100.106.202.56:9500/phase2b2/cuda-ubuntu@sha256:460aa13f0c7a0d0f45b5dcfc16f60cea8f2a41e626ec94d743a3f01c522a1e66',
    registry_digest = 'sha256:460aa13f0c7a0d0f45b5dcfc16f60cea8f2a41e626ec94d743a3f01c522a1e66',
    image_digest = NULL,
    supply_chain_state = 'signed-internal',
    template_version = 'phase2b2',
    cuda_version = '12.8.1',
    catalog_tier = 'internal',
    capabilities_json = '["ssh","cuda","python","pip","virtualenv","ensurepip","git","git-lfs","compilers","cmake","ninja","build-tools","scp","sftp"]',
    qualified_hosts_json = '["rig1","rig2","rig3","rig4"]',
    min_gpu_count = 1,
    max_gpu_count = 5,
    qualification_note = 'Signed Phase 2B.2 image. Single, dual and maximum same-host standard-package counts passed on every marketed GPU family; unrelated mining containers and power limits were preserved.',
    active = 1,
    updated_at = strftime('%s','now')
WHERE id = 'ubuntu-cuda';

UPDATE templates
SET
    name = 'PyTorch + CUDA',
    description = 'PyTorch 2.10.0, CUDA 12.8, NCCL 2.27.5 and a pinned AI/LLM developer library catalog with Python 3.12, pip and venv.',
    image = '100.106.202.56:9500/phase2b2/pytorch-cuda@sha256:7da3a5426adccea0607f0b8f360e066cab44aa18cfc7b25047b64cd3ba46fd70',
    registry_digest = 'sha256:7da3a5426adccea0607f0b8f360e066cab44aa18cfc7b25047b64cd3ba46fd70',
    image_digest = NULL,
    supply_chain_state = 'signed-internal',
    template_version = 'phase2b2',
    cuda_version = '12.8',
    catalog_tier = 'internal',
    capabilities_json = '["ssh","cuda","python","pip","virtualenv","git","build-tools","pytorch","torchvision","torchaudio","scientific-python","llm-development","nccl","distributed"]',
    qualified_hosts_json = '["rig1","rig2","rig3","rig4"]',
    min_gpu_count = 1,
    max_gpu_count = 3,
    qualification_note = 'Signed Phase 2B.2 image. Single, dual and maximum qualified allocations passed CUDA, FP16/BF16, NCCL and dependency checks. Rig 3 multi-GPU is limited to 3 same-NUMA RTX 5080 GPUs and Rig 4 to 2; cross-NUMA sets are not qualified.',
    active = 1,
    updated_at = strftime('%s','now')
WHERE id = 'pytorch-cuda';

UPDATE templates
SET
    name = 'JupyterLab',
    description = 'JupyterLab 4.7 on the signed PyTorch 2.10 AI developer environment with example CUDA notebooks.',
    image = '100.106.202.56:9500/phase2b2/jupyterlab@sha256:5c672f53c5b5a4acdd575f0d4ec640cd7c9203e53f1df4fafc19d65a61b1488d',
    registry_digest = 'sha256:5c672f53c5b5a4acdd575f0d4ec640cd7c9203e53f1df4fafc19d65a61b1488d',
    image_digest = NULL,
    supply_chain_state = 'signed-internal',
    template_version = 'phase2b2',
    cuda_version = '12.8',
    catalog_tier = 'internal',
    capabilities_json = '["ssh","cuda","python","pip","virtualenv","pytorch","jupyterlab","notebooks","llm-development","nccl"]',
    qualified_hosts_json = '["rig1","rig2","rig3","rig4"]',
    min_gpu_count = 1,
    max_gpu_count = 3,
    qualification_note = 'Signed Phase 2B.2 image. Notebook execution, preinstalled AI libraries, pip consistency and multi-GPU NCCL passed. Rig 3 is limited to 3 same-NUMA RTX 5080 GPUs and Rig 4 to 2. Jupyter remains loopback-only; browser ingress is disabled.',
    active = 1,
    updated_at = strftime('%s','now')
WHERE id = 'jupyterlab';

UPDATE templates
SET
    name = 'vLLM Inference',
    description = 'vLLM 0.33.0 with PyTorch 2.14/CUDA 13, authenticated loopback OpenAI-compatible serving, single-GPU and TP2 support.',
    image = '100.106.202.56:9500/phase2b2/vllm-cuda@sha256:344e2e2e7f68c13c34ca6639b94a60eb5c17053afa2365ef0e202916ee9d1929',
    registry_digest = 'sha256:344e2e2e7f68c13c34ca6639b94a60eb5c17053afa2365ef0e202916ee9d1929',
    image_digest = NULL,
    supply_chain_state = 'signed-internal',
    template_version = 'phase2b2',
    cuda_version = '13.0',
    catalog_tier = 'internal',
    capabilities_json = '["ssh","cuda","python","vllm","openai-compatible-api","tensor-parallel","nccl","fp16","bf16"]',
    qualified_hosts_json = '["rig1","rig2","rig3","rig4"]',
    min_gpu_count = 1,
    max_gpu_count = 2,
    qualification_note = 'Signed Phase 2B.2 image. Actual Qwen inference passed on RTX 4080, 4080 SUPER, 4090 and 5080, including same-NUMA TP2 and NCCL. Serving is loopback-only and requires an API key; no unauthenticated model API is exposed.',
    active = 1,
    updated_at = strftime('%s','now')
WHERE id = 'vllm-cuda';

-- The qualification table has a uniqueness constraint on the exact scope.
-- Replace the Phase 1 rows rather than retaining inactive duplicates. The
-- control-plane snapshot keeps historical releases recoverable, and every
-- existing deployment already stores its accepted qualification contract in
-- qualification_json.
DELETE FROM template_qualifications
WHERE template_id IN ('ubuntu-cuda', 'pytorch-cuda', 'jupyterlab', 'vllm-cuda');

INSERT INTO template_qualifications(
    id, template_id, host_id, gpu_model, min_gpu_count, max_gpu_count,
    driver_min, driver_max_exclusive, cuda_version, template_version,
    image_digest, allow_shared_pcie, allow_shared_iommu,
    min_vcpus, min_memory_mb, min_storage_bytes, qualification_state,
    evidence_json, active, validated_at, updated_at,
    signature_required, sbom_required, registry_digest, require_same_numa
) VALUES
(
    'qual-ubuntu-rig1-4080-p2b2', 'ubuntu-cuda', 'rig1',
    'NVIDIA GeForce RTX 4080', 1, 1,
    '580.178.04', '581.0.0', '12.8.1', 'phase2b2',
    'sha256:460aa13f0c7a0d0f45b5dcfc16f60cea8f2a41e626ec94d743a3f01c522a1e66',
    1, 1, 8, 16384, 21474836480, 'internal-qualified',
    '{"source":"docs/PHASE_2B_2_REPORT.md","tests":["python-pip-venv","required-cli-tools","pip-install-in-workspace","cuda-memcpy","single-and-maximum-allocation","miner-preservation"]}',
    1, strftime('%s','now'), strftime('%s','now'), 1, 1,
    'sha256:460aa13f0c7a0d0f45b5dcfc16f60cea8f2a41e626ec94d743a3f01c522a1e66', 0
),
(
    'qual-ubuntu-rig1-4080-super-p2b2', 'ubuntu-cuda', 'rig1',
    'NVIDIA GeForce RTX 4080 SUPER', 1, 3,
    '580.178.04', '581.0.0', '12.8.1', 'phase2b2',
    'sha256:460aa13f0c7a0d0f45b5dcfc16f60cea8f2a41e626ec94d743a3f01c522a1e66',
    1, 1, 8, 16384, 21474836480, 'internal-qualified',
    '{"source":"docs/PHASE_2B_2_REPORT.md","tests":["python-pip-venv","required-cli-tools","pip-install-in-workspace","cuda-memcpy","single-dual-maximum-allocation","miner-preservation"]}',
    1, strftime('%s','now'), strftime('%s','now'), 1, 1,
    'sha256:460aa13f0c7a0d0f45b5dcfc16f60cea8f2a41e626ec94d743a3f01c522a1e66', 0
),
(
    'qual-ubuntu-rig2-4090-p2b2', 'ubuntu-cuda', 'rig2',
    'NVIDIA GeForce RTX 4090', 1, 4,
    '580.178.04', '581.0.0', '12.8.1', 'phase2b2',
    'sha256:460aa13f0c7a0d0f45b5dcfc16f60cea8f2a41e626ec94d743a3f01c522a1e66',
    1, 1, 8, 24576, 21474836480, 'internal-qualified',
    '{"source":"docs/PHASE_2B_2_REPORT.md","tests":["python-pip-venv","required-cli-tools","pip-install-in-workspace","cuda-memcpy","single-dual-four-gpu-allocation","quarantined-gpu-excluded","miner-preservation"]}',
    1, strftime('%s','now'), strftime('%s','now'), 1, 1,
    'sha256:460aa13f0c7a0d0f45b5dcfc16f60cea8f2a41e626ec94d743a3f01c522a1e66', 0
),
(
    'qual-ubuntu-rig3-5080-p2b2', 'ubuntu-cuda', 'rig3',
    'NVIDIA GeForce RTX 5080', 1, 5,
    '580.178.04', '581.0.0', '12.8.1', 'phase2b2',
    'sha256:5f6fe5c90d9aee0e3b79607565fd458544c2f9c0f2cdc4a8d35852e00e07e46d',
    1, 1, 8, 16384, 21474836480, 'internal-qualified',
    '{"source":"docs/PHASE_2B_2_REPORT.md","tests":["python-pip-venv","required-cli-tools","pip-install-in-workspace","cuda-memcpy","single-dual-shared-iommu-five-gpu-allocation","miner-preservation"]}',
    1, strftime('%s','now'), strftime('%s','now'), 1, 1,
    'sha256:460aa13f0c7a0d0f45b5dcfc16f60cea8f2a41e626ec94d743a3f01c522a1e66', 0
),
(
    'qual-ubuntu-rig4-5080-p2b2', 'ubuntu-cuda', 'rig4',
    'NVIDIA GeForce RTX 5080', 1, 5,
    '580.196.07', '581.0.0', '12.8.1', 'phase2b2',
    'sha256:5f6fe5c90d9aee0e3b79607565fd458544c2f9c0f2cdc4a8d35852e00e07e46d',
    1, 1, 8, 16384, 21474836480, 'internal-qualified',
    '{"source":"docs/PHASE_2B_2_REPORT.md","tests":["python-pip-venv","required-cli-tools","pip-install-in-workspace","cuda-memcpy","single-dual-five-gpu-allocation","miner-preservation"]}',
    1, strftime('%s','now'), strftime('%s','now'), 1, 1,
    'sha256:460aa13f0c7a0d0f45b5dcfc16f60cea8f2a41e626ec94d743a3f01c522a1e66', 0
),
(
    'qual-pytorch-rig1-4080-p2b2', 'pytorch-cuda', 'rig1',
    'NVIDIA GeForce RTX 4080', 1, 1,
    '580.178.04', '581.0.0', '12.8', 'phase2b2',
    'sha256:7da3a5426adccea0607f0b8f360e066cab44aa18cfc7b25047b64cd3ba46fd70',
    1, 1, 8, 16384, 21474836480, 'internal-qualified',
    '{"source":"docs/PHASE_2B_2_REPORT.md","tests":["all-preinstalled-library-imports","python-pip-venv-cowsay","fp16-bf16-matmul","single-gpu-allocation","miner-preservation"]}',
    1, strftime('%s','now'), strftime('%s','now'), 1, 1,
    'sha256:7da3a5426adccea0607f0b8f360e066cab44aa18cfc7b25047b64cd3ba46fd70', 0
),
(
    'qual-pytorch-rig1-4080-super-p2b2', 'pytorch-cuda', 'rig1',
    'NVIDIA GeForce RTX 4080 SUPER', 1, 3,
    '580.178.04', '581.0.0', '12.8', 'phase2b2',
    'sha256:7da3a5426adccea0607f0b8f360e066cab44aa18cfc7b25047b64cd3ba46fd70',
    1, 1, 8, 16384, 21474836480, 'internal-qualified',
    '{"source":"docs/PHASE_2B_2_REPORT.md","tests":["all-preinstalled-library-imports","python-pip-venv-cowsay","fp16-bf16-matmul","nccl-all-reduce","single-dual-three-gpu-allocation","miner-preservation"]}',
    1, strftime('%s','now'), strftime('%s','now'), 1, 1,
    'sha256:7da3a5426adccea0607f0b8f360e066cab44aa18cfc7b25047b64cd3ba46fd70', 0
),
(
    'qual-pytorch-rig2-4090-p2b2', 'pytorch-cuda', 'rig2',
    'NVIDIA GeForce RTX 4090', 1, 4,
    '580.178.04', '581.0.0', '12.8', 'phase2b2',
    'sha256:7da3a5426adccea0607f0b8f360e066cab44aa18cfc7b25047b64cd3ba46fd70',
    1, 1, 8, 24576, 21474836480, 'internal-qualified',
    '{"source":"docs/PHASE_2B_2_REPORT.md","tests":["all-preinstalled-library-imports","python-pip-venv-cowsay","fp16-bf16-matmul","nccl-all-reduce","single-dual-four-gpu-allocation","quarantined-gpu-excluded","miner-preservation"]}',
    1, strftime('%s','now'), strftime('%s','now'), 1, 1,
    'sha256:7da3a5426adccea0607f0b8f360e066cab44aa18cfc7b25047b64cd3ba46fd70', 0
),
(
    'qual-pytorch-rig3-5080-p2b2', 'pytorch-cuda', 'rig3',
    'NVIDIA GeForce RTX 5080', 1, 3,
    '580.178.04', '581.0.0', '12.8', 'phase2b2',
    'sha256:b881ee271be481c1d9bee8d59c320c1ff636471722673262f700e609a6e063ea',
    1, 1, 8, 16384, 21474836480, 'internal-qualified',
    '{"source":"docs/PHASE_2B_2_REPORT.md","tests":["all-preinstalled-library-imports","python-pip-venv-cowsay","fp16-bf16-matmul","nccl-all-reduce","same-numa-single-dual-three-gpu-allocation","shared-iommu-pair","cross-numa-rejected","miner-preservation"]}',
    1, strftime('%s','now'), strftime('%s','now'), 1, 1,
    'sha256:7da3a5426adccea0607f0b8f360e066cab44aa18cfc7b25047b64cd3ba46fd70', 1
),
(
    'qual-pytorch-rig4-5080-p2b2', 'pytorch-cuda', 'rig4',
    'NVIDIA GeForce RTX 5080', 1, 2,
    '580.196.07', '581.0.0', '12.8', 'phase2b2',
    'sha256:b881ee271be481c1d9bee8d59c320c1ff636471722673262f700e609a6e063ea',
    1, 1, 8, 16384, 21474836480, 'internal-qualified',
    '{"source":"docs/PHASE_2B_2_REPORT.md","tests":["all-preinstalled-library-imports","python-pip-venv-cowsay","fp16-bf16-matmul","nccl-all-reduce","same-numa-single-dual-allocation","cross-numa-maximum-allocation-rejected","miner-preservation"]}',
    1, strftime('%s','now'), strftime('%s','now'), 1, 1,
    'sha256:7da3a5426adccea0607f0b8f360e066cab44aa18cfc7b25047b64cd3ba46fd70', 1
),
(
    'qual-jupyter-rig1-4080-p2b2', 'jupyterlab', 'rig1',
    'NVIDIA GeForce RTX 4080', 1, 1,
    '580.178.04', '581.0.0', '12.8', 'phase2b2',
    'sha256:5c672f53c5b5a4acdd575f0d4ec640cd7c9203e53f1df4fafc19d65a61b1488d',
    1, 1, 8, 16384, 21474836480, 'internal-qualified',
    '{"source":"docs/PHASE_2B_2_REPORT.md","tests":["jupyter-version","notebook-execution","library-imports","pip-check","single-gpu-allocation","browser-ingress-disabled"]}',
    1, strftime('%s','now'), strftime('%s','now'), 1, 1,
    'sha256:5c672f53c5b5a4acdd575f0d4ec640cd7c9203e53f1df4fafc19d65a61b1488d', 0
),
(
    'qual-jupyter-rig1-4080-super-p2b2', 'jupyterlab', 'rig1',
    'NVIDIA GeForce RTX 4080 SUPER', 1, 3,
    '580.178.04', '581.0.0', '12.8', 'phase2b2',
    'sha256:5c672f53c5b5a4acdd575f0d4ec640cd7c9203e53f1df4fafc19d65a61b1488d',
    1, 1, 8, 16384, 21474836480, 'internal-qualified',
    '{"source":"docs/PHASE_2B_2_REPORT.md","tests":["jupyter-version","notebook-execution","library-imports","pip-check","nccl-all-reduce","single-dual-three-gpu-allocation","browser-ingress-disabled"]}',
    1, strftime('%s','now'), strftime('%s','now'), 1, 1,
    'sha256:5c672f53c5b5a4acdd575f0d4ec640cd7c9203e53f1df4fafc19d65a61b1488d', 0
),
(
    'qual-jupyter-rig2-4090-p2b2', 'jupyterlab', 'rig2',
    'NVIDIA GeForce RTX 4090', 1, 4,
    '580.178.04', '581.0.0', '12.8', 'phase2b2',
    'sha256:5c672f53c5b5a4acdd575f0d4ec640cd7c9203e53f1df4fafc19d65a61b1488d',
    1, 1, 8, 24576, 21474836480, 'internal-qualified',
    '{"source":"docs/PHASE_2B_2_REPORT.md","tests":["jupyter-version","notebook-execution","library-imports","pip-check","nccl-all-reduce","single-dual-four-gpu-allocation","browser-ingress-disabled"]}',
    1, strftime('%s','now'), strftime('%s','now'), 1, 1,
    'sha256:5c672f53c5b5a4acdd575f0d4ec640cd7c9203e53f1df4fafc19d65a61b1488d', 0
),
(
    'qual-jupyter-rig3-5080-p2b2', 'jupyterlab', 'rig3',
    'NVIDIA GeForce RTX 5080', 1, 3,
    '580.178.04', '581.0.0', '12.8', 'phase2b2',
    'sha256:d291a76bea0c769612cc56d684d7cd989789d94b9e3785d17d6b37e9fa4e9b53',
    1, 1, 8, 16384, 21474836480, 'internal-qualified',
    '{"source":"docs/PHASE_2B_2_REPORT.md","tests":["jupyter-version","notebook-execution","library-imports","pip-check","nccl-all-reduce","same-numa-single-dual-three-gpu-allocation","browser-ingress-disabled"]}',
    1, strftime('%s','now'), strftime('%s','now'), 1, 1,
    'sha256:5c672f53c5b5a4acdd575f0d4ec640cd7c9203e53f1df4fafc19d65a61b1488d', 1
),
(
    'qual-jupyter-rig4-5080-p2b2', 'jupyterlab', 'rig4',
    'NVIDIA GeForce RTX 5080', 1, 2,
    '580.196.07', '581.0.0', '12.8', 'phase2b2',
    'sha256:d291a76bea0c769612cc56d684d7cd989789d94b9e3785d17d6b37e9fa4e9b53',
    1, 1, 8, 16384, 21474836480, 'internal-qualified',
    '{"source":"docs/PHASE_2B_2_REPORT.md","tests":["jupyter-version","notebook-execution","library-imports","pip-check","nccl-all-reduce","same-numa-single-dual-allocation","browser-ingress-disabled"]}',
    1, strftime('%s','now'), strftime('%s','now'), 1, 1,
    'sha256:5c672f53c5b5a4acdd575f0d4ec640cd7c9203e53f1df4fafc19d65a61b1488d', 1
),
(
    'qual-vllm-rig1-4080-p2b2', 'vllm-cuda', 'rig1',
    'NVIDIA GeForce RTX 4080', 1, 1,
    '580.178.04', '581.0.0', '13.0', 'phase2b2',
    'sha256:344e2e2e7f68c13c34ca6639b94a60eb5c17053afa2365ef0e202916ee9d1929',
    1, 1, 8, 16384, 21474836480, 'internal-qualified',
    '{"source":"docs/PHASE_2B_2_REPORT.md","tests":["vllm-0.33.0","qwen-inference","authenticated-loopback-api","pip-check","single-gpu-allocation","miner-preservation"]}',
    1, strftime('%s','now'), strftime('%s','now'), 1, 1,
    'sha256:344e2e2e7f68c13c34ca6639b94a60eb5c17053afa2365ef0e202916ee9d1929', 0
),
(
    'qual-vllm-rig1-4080-super-p2b2', 'vllm-cuda', 'rig1',
    'NVIDIA GeForce RTX 4080 SUPER', 1, 2,
    '580.178.04', '581.0.0', '13.0', 'phase2b2',
    'sha256:344e2e2e7f68c13c34ca6639b94a60eb5c17053afa2365ef0e202916ee9d1929',
    1, 1, 8, 16384, 21474836480, 'internal-qualified',
    '{"source":"docs/PHASE_2B_2_REPORT.md","tests":["vllm-0.33.0","qwen-inference","authenticated-loopback-api","pip-check","nccl-all-reduce","single-and-tp2-allocation","miner-preservation"]}',
    1, strftime('%s','now'), strftime('%s','now'), 1, 1,
    'sha256:344e2e2e7f68c13c34ca6639b94a60eb5c17053afa2365ef0e202916ee9d1929', 0
),
(
    'qual-vllm-rig2-4090-p2b2', 'vllm-cuda', 'rig2',
    'NVIDIA GeForce RTX 4090', 1, 2,
    '580.178.04', '581.0.0', '13.0', 'phase2b2',
    'sha256:344e2e2e7f68c13c34ca6639b94a60eb5c17053afa2365ef0e202916ee9d1929',
    1, 1, 8, 24576, 21474836480, 'internal-qualified',
    '{"source":"docs/PHASE_2B_2_REPORT.md","tests":["vllm-0.33.0","qwen-inference","authenticated-loopback-api","pip-check","nccl-all-reduce","single-and-tp2-allocation","quarantined-gpu-excluded","miner-preservation"]}',
    1, strftime('%s','now'), strftime('%s','now'), 1, 1,
    'sha256:344e2e2e7f68c13c34ca6639b94a60eb5c17053afa2365ef0e202916ee9d1929', 0
),
(
    'qual-vllm-rig3-5080-p2b2', 'vllm-cuda', 'rig3',
    'NVIDIA GeForce RTX 5080', 1, 2,
    '580.178.04', '581.0.0', '13.0', 'phase2b2',
    'sha256:5f47e78b6daea564906b18c2dbc4a362cd0d438d15f72b2cf6f78f7c0370a8b7',
    1, 1, 8, 16384, 21474836480, 'internal-qualified',
    '{"source":"docs/PHASE_2B_2_REPORT.md","tests":["vllm-0.33.0","qwen-inference","authenticated-loopback-api","pip-check","nccl-all-reduce","same-numa-single-and-tp2-allocation","miner-preservation"]}',
    1, strftime('%s','now'), strftime('%s','now'), 1, 1,
    'sha256:344e2e2e7f68c13c34ca6639b94a60eb5c17053afa2365ef0e202916ee9d1929', 1
),
(
    'qual-vllm-rig4-5080-p2b2', 'vllm-cuda', 'rig4',
    'NVIDIA GeForce RTX 5080', 1, 2,
    '580.196.07', '581.0.0', '13.0', 'phase2b2',
    'sha256:5f47e78b6daea564906b18c2dbc4a362cd0d438d15f72b2cf6f78f7c0370a8b7',
    1, 1, 8, 16384, 21474836480, 'internal-qualified',
    '{"source":"docs/PHASE_2B_2_REPORT.md","tests":["vllm-0.33.0","qwen-inference","authenticated-loopback-api","pip-check","nccl-all-reduce","same-numa-single-and-tp2-allocation","miner-preservation"]}',
    1, strftime('%s','now'), strftime('%s','now'), 1, 1,
    'sha256:344e2e2e7f68c13c34ca6639b94a60eb5c17053afa2365ef0e202916ee9d1929', 1
);
