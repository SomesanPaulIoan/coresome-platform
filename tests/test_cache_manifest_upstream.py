from __future__ import annotations

import importlib.util
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "phase3c" / "verify_model_cache_manifests.py"


def load_script():
    spec = importlib.util.spec_from_file_location(
        "verify_model_cache_manifests", SCRIPT
    )
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class CacheManifestUpstreamTests(unittest.TestCase):
    def manifest(self) -> dict:
        return {
            "schema_version": 1,
            "cache_id": "test-model",
            "model_id": "owner/model",
            "visibility": "public",
            "requires_token": False,
            "revision": "a" * 40,
            "license": {
                "spdx": "MIT",
                "redistribution_allowed": True,
                "reviewed_by": "test",
            },
            "total_bytes": 10,
            "files": [
                {
                    "path": "weights.safetensors",
                    "size_bytes": 10,
                    "sha256": "b" * 64,
                }
            ],
        }

    def test_compares_pinned_lfs_digest_and_size(self) -> None:
        manifest = self.manifest()
        upstream = {
            "siblings": [
                {
                    "rfilename": "weights.safetensors",
                    "size": 10,
                    "lfs": {"sha256": "b" * 64},
                }
            ]
        }
        self.assertEqual(load_script().compare_manifest(manifest, upstream), [])
        upstream["siblings"][0]["lfs"]["sha256"] = "c" * 64
        errors = load_script().compare_manifest(manifest, upstream)
        self.assertTrue(any("LFS SHA-256 mismatch" in error for error in errors))


if __name__ == "__main__":
    unittest.main()
