from __future__ import annotations

import unittest

from tools.live_qualification import (
    REGISTRY_IMAGE_RE,
    workload_script,
)
from tools.phase3c_fleet_qualification import (
    adaptive_resources,
    select_for_count,
)


class LiveQualificationToolTests(unittest.TestCase):
    def test_signed_reference_requires_registry_manifest_digest(self) -> None:
        reference = (
            "100.106.202.56:9500/coresome/pytorch-cuda@"
            "sha256:" + "a" * 64
        )
        match = REGISTRY_IMAGE_RE.fullmatch(reference)
        self.assertIsNotNone(match)
        assert match is not None
        self.assertEqual(match.group(1), "sha256:" + "a" * 64)
        self.assertIsNone(
            REGISTRY_IMAGE_RE.fullmatch(
                "100.106.202.56:9500/coresome/pytorch-cuda:phase2b2"
            )
        )
        self.assertIsNone(
            REGISTRY_IMAGE_RE.fullmatch(
                "coresome/pytorch-cuda@sha256:" + "a" * 63
            )
        )

    def test_pytorch_qualification_checks_catalog_and_nccl(self) -> None:
        script = workload_script("pytorch-cuda", 4)
        for required in (
            '"torch"',
            '"transformers"',
            '"accelerate"',
            '"python", "-m", "pip", "check"',
            '"python", "-m", "venv", "--system-site-packages"',
            '"cowsay==6.1"',
            "/opt/coresome/distributed_bench.py",
            '"--world-size", str(count)',
            'count != 4',
        ):
            self.assertIn(required, script)

    def test_ubuntu_qualification_checks_every_visible_gpu_and_mixed_models(self) -> None:
        script = workload_script(
            "ubuntu-cuda",
            4,
            [
                "NVIDIA GeForce RTX 4080",
                "NVIDIA GeForce RTX 4080 SUPER",
                "NVIDIA GeForce RTX 4080 SUPER",
                "NVIDIA GeForce RTX 4080 SUPER",
            ],
        )
        compile(script, "live-ubuntu-qualification", "exec")
        self.assertIn("len(devices) != 4", script)
        self.assertIn(
            '"NVIDIA GeForce RTX 4080": 1, '
            '"NVIDIA GeForce RTX 4080 SUPER": 3',
            script,
        )
        self.assertIn('"cuda_driver_ok"', script)

    def test_qwen_qualification_uses_clean_offline_cache(self) -> None:
        script = workload_script("pytorch-qwen", 2)
        compile(script, "live-qwen-qualification", "exec")
        for required in (
            "Qwen/Qwen2.5-7B-Instruct",
            "HfApi().model_info(model_id)",
            "revision=revision",
            '"HF_HUB_OFFLINE": "1"',
            '"TRANSFORMERS_OFFLINE": "1"',
            '"--max-new-tokens",',
            "interrupted_download_recovery",
            '"partial_cache_bytes"',
            '"retry_completed": True',
        ):
            self.assertIn(required, script)

    def test_vllm_qualification_requires_auth_nccl_and_tensor_parallelism(self) -> None:
        script = workload_script("vllm", 2)
        compile(script, "live-vllm-qualification", "exec")
        for required in (
            "Qwen/Qwen2.5-0.5B-Instruct",
            '"--tensor-parallel-size"',
            '"--api-key"',
            '"--host"',
            '"127.0.0.1"',
            '"unauthenticated_api_status"',
            '"nccl_probe_seconds"',
            "torch.distributed.run",
            '"tokens_per_second"',
            '"cold_first_request_seconds"',
            '"inference_runs"',
            '"gpu_snapshot_after_inference"',
        ):
            self.assertIn(required, script)

    def test_jupyter_qualification_checks_libraries_and_nccl(self) -> None:
        script = workload_script("jupyterlab", 3)
        compile(script, "live-jupyter-qualification", "exec")
        self.assertNotIn("EXPECTED_CACHE_IDS_JSON", script)
        for required in (
            '["python", "-m", "pip", "check"]',
            '["jupyter", "--version"]',
            "import transformers",
            "import accelerate",
            '"--mode", "nccl"',
            "device_count() != 3",
            '"pip_check": "passed"',
        ):
            self.assertIn(required, script)

    def test_jupyter_qualification_handles_optional_finetune_cache(self) -> None:
        script = workload_script(
            "jupyterlab",
            1,
            model_cache_ids=["qwen3-0.6b"],
        )
        compile(script, "live-jupyter-finetune-qualification", "exec")
        self.assertIn('if "qwen3-0.6b" in ["qwen3-0.6b"]:', script)
        self.assertIn("finetune-lora-executed.ipynb", script)

    def test_fleet_qualification_sizes_and_selects_mixed_same_host_gpus(self) -> None:
        mixed = [
            {
                "uuid": "GPU-1",
                "model": "NVIDIA GeForce RTX 4080",
                "vram_mb": 16376,
            }
        ] + [
            {
                "uuid": f"GPU-SUPER-{index}",
                "model": "NVIDIA GeForce RTX 4080 SUPER",
                "vram_mb": 16376,
            }
            for index in range(1, 4)
        ]
        selected = select_for_count(mixed, 2)
        self.assertEqual(
            {gpu["model"] for gpu in selected},
            {"NVIDIA GeForce RTX 4080", "NVIDIA GeForce RTX 4080 SUPER"},
        )

        rig3 = [{"uuid": f"GPU-{i}", "model": "RTX 5080", "vram_mb": 16303} for i in range(6)]
        vcpus, memory_mb, storage_gb = adaptive_resources(
            {"usable_vcpus": 43, "usable_memory_mb": 113129},
            rig3,
        )
        self.assertEqual((vcpus, memory_mb, storage_gb), (42, 96 * 1024, 120))

        rig2 = [{"uuid": f"GPU-{i}", "model": "RTX 4090", "vram_mb": 24564} for i in range(5)]
        vcpus, memory_mb, storage_gb = adaptive_resources(
            {"usable_vcpus": 42, "usable_memory_mb": 112989},
            rig2,
        )
        self.assertEqual((vcpus, memory_mb, storage_gb), (40, 110 * 1024, 100))

    def test_shared_cache_sdxl_and_vllm_qualification_scripts(self) -> None:
        sdxl = workload_script(
            "comfyui-sdxl",
            1,
            model_id="comfyui-image-sdxl-base-1.0",
            model_cache_ids=["sdxl-base-1.0"],
        )
        compile(sdxl, "comfyui-sdxl-qualification", "exec")
        for required in (
            "/opt/coresome/models/sdxl-base-1.0/sd_xl_base_1.0.safetensors",
            '"workflow": "text_to_image"',
            '"workflow": "image_to_image"',
            '"selected_model_id"',
            'width != 1024',
            'path if path.startswith("/") else "/" + path',
        ):
            self.assertIn(required, sdxl)

        vllm = workload_script(
            "vllm-cache",
            2,
            model_id="vllm-deepseek-r1-distill-qwen-7b",
            model_cache_ids=["deepseek-r1-distill-qwen-7b"],
        )
        compile(vllm, "vllm-cache-qualification", "exec")
        for required in (
            '"HF_HUB_OFFLINE": "1"',
            '"TRANSFORMERS_OFFLINE": "1"',
            '"--enforce-eager"',
            '"--max-model-len"',
            'unauthenticated_status != 401',
            'shared_checkpoint_readonly',
            'workspace_weights',
            'if 2 not in {1, 2}:',
            'str(tensor_parallel_size)',
        ):
            self.assertIn(required, vllm)

    def test_existing_comfyui_workflows_are_revalidated_on_new_image(self) -> None:
        sd15 = workload_script("comfyui-sd15", 1)
        compile(sd15, "comfyui-sd15-qualification", "exec")
        for required in (
            '"model_id": "sd15"',
            '"workflow": "text_to_image"',
            '"workflow": "image_to_image"',
            '"workflow": "upscale"',
            "/api/models/download",
        ):
            self.assertIn(required, sd15)

        wan = workload_script("comfyui-wan", 1)
        compile(wan, "comfyui-wan-qualification", "exec")
        for required in (
            '"model_id": "wan21-t2v-1.3b"',
            '"workflow": "text_to_video"',
            '"length": 9',
            "1a45dfa3",
        ):
            self.assertIn(required, wan)


if __name__ == "__main__":
    unittest.main()
