from __future__ import annotations

import hashlib
import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from coresome import application_server
from coresome.model_cache import HostModelCache, ModelCacheError, validate_manifest
from coresome.workloads import InstancesManager, WorkloadError


class OllamaSharedCacheTests(unittest.TestCase):
    def oci_manifest(self, payload: bytes, inline: str) -> dict:
        digest = hashlib.sha256(payload).hexdigest()
        inline_bytes = inline.encode("utf-8")
        return {
            "schema_version": 1,
            "cache_id": "ollama-example-7b",
            "model_id": "library/example",
            "visibility": "public",
            "requires_token": False,
            "source_type": "ollama-oci",
            "revision": "sha256:" + "a" * 64,
            "license": {
                "spdx": "Apache-2.0",
                "redistribution_allowed": True,
                "reviewed_by": "test",
            },
            "total_bytes": len(payload) + len(inline_bytes),
            "files": [
                {
                    "path": f"blobs/sha256-{digest}",
                    "size_bytes": len(payload),
                    "sha256": digest,
                    "source_url": (
                        "https://registry.ollama.ai/v2/library/example/"
                        f"blobs/sha256:{digest}"
                    ),
                },
                {
                    "path": "manifests/registry.ollama.ai/library/example/7b",
                    "size_bytes": len(inline_bytes),
                    "sha256": hashlib.sha256(inline_bytes).hexdigest(),
                    "content": inline,
                },
            ],
        }

    def test_oci_manifest_is_content_addressed_and_source_url_is_restricted(self) -> None:
        manifest = self.oci_manifest(b"gguf-model", '{"schemaVersion":2}')
        summary = validate_manifest(manifest, budget_bytes=1024 * 1024)
        self.assertEqual(summary["source_type"], "ollama-oci")

        manifest["files"][0]["source_url"] = (
            "https://registry.ollama.ai/v2/library/example/blobs/sha256:" + "b" * 64
        )
        with self.assertRaisesRegex(Exception, "not pinned"):
            validate_manifest(manifest, budget_bytes=1024 * 1024)
        manifest = self.oci_manifest(b"gguf-model", '{"schemaVersion":2}')
        manifest["files"][0]["source_url"] = (
            "https://example.invalid/v2/library/example/blobs/sha256:"
            + manifest["files"][0]["sha256"]
        )
        with self.assertRaisesRegex(Exception, "not pinned"):
            validate_manifest(manifest, budget_bytes=1024 * 1024)

    def test_inline_artifacts_are_written_without_network(self) -> None:
        manifest = self.oci_manifest(b"gguf-model", '{"schemaVersion":2}')
        inline = manifest["files"][1]
        with tempfile.TemporaryDirectory() as temporary:
            cache = HostModelCache(
                {
                    "model_cache_dir": temporary,
                    "model_cache_budget_gib": 1,
                    "model_cache_min_free_gib": 0,
                }
            )
            destination = Path(temporary) / inline["path"]
            cache._download_file(manifest, inline, destination, None)
            self.assertEqual(destination.read_text(encoding="utf-8"), '{"schemaVersion":2}')

    def test_artifact_write_preserves_twenty_percent_filesystem_reserve(self) -> None:
        manifest = self.oci_manifest(b"gguf-model", '{"schemaVersion":2}')
        inline = manifest["files"][1]
        with tempfile.TemporaryDirectory() as temporary:
            cache = HostModelCache({
                "model_cache_dir": temporary,
                "model_cache_min_free_gib": 0,
            })
            destination = Path(temporary) / inline["path"]
            disk = SimpleNamespace(total=1000, free=200 + inline["size_bytes"] - 1)
            with mock.patch.object(shutil, "disk_usage", return_value=disk):
                with self.assertRaisesRegex(ModelCacheError, "reserved SSD headroom"):
                    cache._download_file(manifest, inline, destination, None)
            self.assertFalse(destination.exists())

    def test_runtime_merges_ollama_stores_without_copying_blobs(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            cache_root = root / "cache"
            runtime = root / "runtime"
            runtime.mkdir()
            source = cache_root / "ollama-qwen3-8b" / "revision"
            (source / "blobs").mkdir(parents=True)
            (source / "manifests/registry.ollama.ai/library/qwen3").mkdir(parents=True)
            blob = source / "blobs/sha256-example"
            blob.write_bytes(b"blob")
            blob.chmod(0o444)
            revision_hex = "c" * 64
            manifest_blob = source / "blobs" / f"sha256-{revision_hex}"
            manifest_blob.write_bytes(b"registry manifest")
            manifest_blob.chmod(0o444)
            model_manifest = (
                source / "manifests/registry.ollama.ai/library/qwen3/8b"
            )
            model_manifest.write_text("{}", encoding="utf-8")
            manager = SimpleNamespace(model_cache=SimpleNamespace(root=cache_root))
            mounts = [
                {
                    "cache_id": "ollama-qwen3-8b",
                    "source": str(source),
                    "destination": "/opt/coresome/models/ollama-qwen3-8b",
                    "revision": f"sha256:{revision_hex}",
                }
            ]
            prepared = InstancesManager._prepare_ollama_model_store(
                manager, runtime, mounts
            )
            self.assertTrue(prepared)
            store = runtime / "ollama-models"
            merged_blob = store / "blobs/sha256-example"
            self.assertFalse(merged_blob.is_symlink())
            self.assertEqual(merged_blob.stat().st_ino, blob.stat().st_ino)
            merged_manifest = (
                store
                / "manifests/registry.ollama.ai/library/qwen3/8b"
            )
            self.assertEqual(
                merged_manifest.stat().st_ino, model_manifest.stat().st_ino
            )
            self.assertFalse((blob.stat().st_mode & 0o222))
            v2_manifest = (
                store
                / "manifests-v2"
                / "ollama.com"
                / "library"
                / "qwen3"
                / "8b"
            )
            self.assertTrue(v2_manifest.is_symlink())
            self.assertEqual(
                v2_manifest.readlink(),
                Path(f"../../../../blobs/sha256-{revision_hex}"),
            )

    def test_ollama_application_environment_uses_merged_shared_store(self) -> None:
        environment = InstancesManager._container_environment(
            None,
            None,
            "inst-test",
            application_kind="ollama",
            model_cache_mounts=[{"cache_id": "ollama-qwen3-8b"}],
        )
        self.assertEqual(
            environment["OLLAMA_MODELS"], "/run/coresome/ollama-models"
        )
        legacy = InstancesManager._container_environment(
            None,
            None,
            "inst-test",
            application_kind="ollama",
        )
        self.assertEqual(
            legacy["OLLAMA_MODELS"], "/workspace/ollama/models"
        )

    def test_application_catalog_reports_shared_models_without_downloads(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            cache_root = Path(temporary)
            for model_id, manifest in application_server.OLLAMA_MODELS.items():
                library, _, tag = model_id.partition(":")
                target = (
                    cache_root
                    / str(manifest["cache_id"])
                    / "manifests/registry.ollama.ai/library"
                    / library
                    / tag
                )
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text("{}", encoding="utf-8")
                (cache_root / str(manifest["cache_id"]) / "blobs").mkdir(
                    exist_ok=True
                )
            installed = {
                "models": [
                    {"name": model_id, "size": 1024}
                    for model_id in application_server.OLLAMA_MODELS
                ]
            }
            with mock.patch.dict(
                os.environ,
                {"OLLAMA_MODELS": "/run/coresome/ollama-models"},
                clear=False,
            ), mock.patch.object(
                application_server,
                "_upstream_json",
                return_value=(200, installed),
            ), mock.patch.object(
                application_server, "MODEL_CACHE_ROOT", cache_root
            ):
                models = application_server._ollama_models()
                self.assertTrue(all(item["state"] == "ready" for item in models))
                self.assertTrue(all(item["source"] == "shared-cache" for item in models))
                self.assertTrue(all(item["shared_only"] for item in models))
                with self.assertRaisesRegex(ValueError, "read-only host cache"):
                    application_server._start_ollama_download("qwen3:8b")

    def test_checked_in_ollama_manifests_validate(self) -> None:
        root = Path(__file__).resolve().parents[1] / "models" / "cache"
        manifests = sorted(root.glob("ollama-*.json"))
        self.assertGreaterEqual(len(manifests), 5)
        with tempfile.TemporaryDirectory() as temporary:
            cache = HostModelCache(
                {
                    "model_cache_dir": temporary,
                    "model_cache_budget_gib": 200,
                    "model_cache_min_free_gib": 0,
                }
            )
            for path in manifests:
                manifest = json.loads(path.read_text(encoding="utf-8"))
                summary = validate_manifest(manifest, budget_bytes=512 * 1024**3)
                self.assertEqual(summary["source_type"], "ollama-oci")
                self.assertTrue(summary["revision"].startswith("sha256:"))
                revision = cache.revision_dir(manifest)
                self.assertEqual(revision.name, manifest["revision"])


if __name__ == "__main__":
    unittest.main()
