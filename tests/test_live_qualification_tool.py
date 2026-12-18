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
        for required in (
            "Qwen/Qwen2.5-7B-Instruct",
            "HfApi().model_info(model_id)",
            "revision=revision",
            '"HF_HUB_OFFLINE": "1"',
            '"TRANSFORMERS_OFFLINE": "1"',
            '"--max-new-tokens",',
        ):
            self.assertIn(required, script)


if __name__ == "__main__":
    unittest.main()
