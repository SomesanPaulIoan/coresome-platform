from __future__ import annotations

import hashlib
import tempfile
import unittest
from pathlib import Path

from tools.model_cache import CacheManifestError, validate_manifest


class ModelCacheTests(unittest.TestCase):
    def manifest(self, payload: bytes) -> dict:
        return {
            "schema_version": 1,
            "model_id": "Qwen/Qwen2.5-7B-Instruct",
            "visibility": "public",
            "requires_token": False,
            "revision": "1" * 40,
            "license": {
                "spdx": "Apache-2.0",
                "redistribution_allowed": True,
                "reviewed_by": "operator",
            },
            "total_bytes": len(payload),
            "files": [
                {
                    "path": "model.safetensors",
                    "size_bytes": len(payload),
                    "sha256": hashlib.sha256(payload).hexdigest(),
                }
            ],
        }

    def test_manifest_checks_budget_immutable_revision_and_file_hash(self) -> None:
        payload = b"public model bytes"
        manifest = self.manifest(payload)
        summary = validate_manifest(
            manifest, budget_bytes=1024 * 1024
        )
        self.assertEqual(summary["files"], 1)
        self.assertTrue(summary["within_budget"])

        with self.assertRaisesRegex(CacheManifestError, "exceeds"):
            validate_manifest(manifest, budget_bytes=len(payload) - 1)
        manifest["revision"] = "main"
        with self.assertRaisesRegex(CacheManifestError, "immutable"):
            validate_manifest(manifest, budget_bytes=1024)

    def test_private_or_token_gated_models_are_rejected(self) -> None:
        manifest = self.manifest(b"x")
        manifest["visibility"] = "private"
        with self.assertRaisesRegex(CacheManifestError, "public"):
            validate_manifest(manifest, budget_bytes=1024)
        manifest = self.manifest(b"x")
        manifest["requires_token"] = True
        with self.assertRaisesRegex(CacheManifestError, "token-gated"):
            validate_manifest(manifest, budget_bytes=1024)

    def test_local_cache_verification_rejects_modified_files(self) -> None:
        payload = b"public model bytes"
        manifest = self.manifest(payload)
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            path = root / "model.safetensors"
            path.write_bytes(payload)
            verified = validate_manifest(
                manifest,
                budget_bytes=1024,
                cache_root=root,
            )
            self.assertEqual(verified["verified_files"], 1)
            path.write_bytes(b"tampered")
            with self.assertRaisesRegex(CacheManifestError, "size mismatch"):
                validate_manifest(
                    manifest,
                    budget_bytes=1024,
                    cache_root=root,
                )


if __name__ == "__main__":
    unittest.main()
