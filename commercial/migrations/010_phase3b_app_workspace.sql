ALTER TABLE workspace_sessions
ADD COLUMN application_kind TEXT;

ALTER TABLE templates
ADD COLUMN application_category TEXT NOT NULL DEFAULT 'ai_development';

ALTER TABLE templates
ADD COLUMN application_summary TEXT NOT NULL DEFAULT '';

ALTER TABLE templates
ADD COLUMN application_action_label TEXT NOT NULL DEFAULT '';

ALTER TABLE templates
ADD COLUMN application_browser_mode TEXT NOT NULL DEFAULT 'terminal'
    CHECK (application_browser_mode IN ('terminal', 'jupyter', 'guided', 'none'));

ALTER TABLE templates
ADD COLUMN application_kind TEXT;

ALTER TABLE templates
ADD COLUMN application_port INTEGER;

ALTER TABLE templates
ADD COLUMN application_health_path TEXT;

ALTER TABLE templates
ADD COLUMN model_options_json TEXT NOT NULL DEFAULT '[]';

ALTER TABLE templates
ADD COLUMN application_order INTEGER NOT NULL DEFAULT 100;

ALTER TABLE templates
ADD COLUMN application_featured INTEGER NOT NULL DEFAULT 0;

ALTER TABLE templates
ADD COLUMN application_min_vram_gb INTEGER NOT NULL DEFAULT 0;

ALTER TABLE templates
ADD COLUMN application_recommended_vram_gb INTEGER NOT NULL DEFAULT 0;

UPDATE templates
SET
    application_category = 'ai_development',
    application_summary = 'Ubuntu 24.04 with CUDA 12.8.1, Python, pip, venv, compilers and a browser terminal.',
    application_action_label = 'Open Terminal',
    application_browser_mode = 'terminal',
    model_options_json = '[]',
    application_order = 30,
    application_featured = 0,
    application_min_vram_gb = 0,
    application_recommended_vram_gb = 16
WHERE id = 'ubuntu-cuda';

UPDATE templates
SET
    application_category = 'ai_development',
    application_summary = 'PyTorch 2.10, CUDA 12.8, NCCL and a pinned scientific AI library catalog for single- and multi-GPU work.',
    application_action_label = 'Open Terminal',
    application_browser_mode = 'terminal',
    model_options_json = '[{"id":"qwen2.5-7b-instruct","name":"Qwen 2.5 7B Instruct","license":"Apache-2.0","note":"Download size and GPU fit depend on precision and task. Inspect before downloading."}]',
    application_order = 20,
    application_featured = 1,
    application_min_vram_gb = 0,
    application_recommended_vram_gb = 24
WHERE id = 'pytorch-cuda';

UPDATE templates
SET
    application_category = 'ai_development',
    application_summary = 'JupyterLab 4.7 on PyTorch 2.10 and CUDA 12.8 with example CUDA notebooks and an encrypted local workspace.',
    application_action_label = 'Open JupyterLab',
    application_browser_mode = 'jupyter',
    model_options_json = '[]',
    application_order = 10,
    application_featured = 1,
    application_min_vram_gb = 0,
    application_recommended_vram_gb = 24
WHERE id = 'jupyterlab';

UPDATE templates
SET
    application_category = 'language_models',
    application_summary = 'vLLM 0.33 with authenticated loopback serving, tensor parallelism, FP16/BF16 and an OpenAI-compatible local API.',
    application_action_label = 'Open Terminal',
    application_browser_mode = 'terminal',
    model_options_json = '[{"id":"qwen2.5-7b-instruct","name":"Qwen 2.5 7B Instruct","license":"Apache-2.0","configurations":[1,2]}]',
    application_order = 40,
    application_featured = 1,
    application_min_vram_gb = 0,
    application_recommended_vram_gb = 24
WHERE id = 'vllm-cuda';
