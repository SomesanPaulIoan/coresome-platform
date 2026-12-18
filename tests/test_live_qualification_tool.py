from __future__ import annotations

import unittest

from tools.live_qualification import (
    REGISTRY_IMAGE_RE,
    workload_script,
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


if __name__ == "__main__":
    unittest.main()
