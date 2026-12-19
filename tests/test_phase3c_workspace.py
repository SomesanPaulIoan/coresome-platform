from __future__ import annotations

import hashlib
import json
import os
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from commercial.pricing import (
    interval_cost,
    quote_snapshot,
    snapshot_from_pricing_row,
)
from commercial.service import CommercialService
from coresome.model_cache import HostModelCache, ModelCacheError, validate_manifest
from tests.test_commercial_platform import (
    MODEL,
    CommercialFixture,
    FakeGateway,
)
from tests.test_phase1_core import CoreFixture, SSH_KEY
from coresome.common import utc_now
from coresome.scheduler import NoCapacityError


def _capture_exception(callback, failures: list[BaseException]) -> None:
    try:
        callback()
    except BaseException as error:  # pragma: no cover - surfaced by assertion
        failures.append(error)


class StorageOnlyLifecycleTests(unittest.TestCase):
    def setUp(self) -> None:
        self.fixture = CoreFixture()
        self.fixture.add_host("rig-a", "phase3c", 2)

    def tearDown(self) -> None:
        self.fixture.close()

    def complete(self, host: str, result: dict) -> dict:
        command = self.fixture.core.claim_command(host)
        self.assertIsNotNone(command)
        assert command is not None
        self.fixture.core.command_result(
            host,
            command["id"],
            success=True,
            result=result,
            error=None,
        )
        return command

    def create_ready(self, name: str = "storage-only") -> dict:
        instance = self.fixture.core.scheduler.create_instance(
            {
                "name": name,
                "image": "coresome/cuda-ubuntu:phase1",
                "gpu_count": 1,
                "vcpus": 4,
                "memory_mb": 8192,
                "disk_gb": 40,
                "ssh_public_key": SSH_KEY,
            }
        )
        self.complete("rig-a", {"prepared_at": utc_now()})
        self.complete(
            "rig-a",
            {
                "ready_at": time.time(),
                "ssh_host": "100.64.0.1",
                "ssh_port": 22000,
                "container_name": f"container-{name}",
                "latencies_s": {},
            },
        )
        return self.fixture.core.scheduler.get_instance(instance["id"])

    def stop(self, instance_id: str) -> None:
        self.fixture.core.request_stop(instance_id)
        claimed = [
            gpu["uuid"]
            for gpu in self.fixture.core.overview()["gpus"]
            if gpu["instance_id"] == instance_id
        ]
        command = self.complete(
            "rig-a",
            {
                "stopped_at": time.time(),
                "mining_recovered": True,
                "mining_started_by_gpu": {gpu: True for gpu in claimed},
                "latencies_s": {},
            },
        )
        self.assertEqual(command["kind"], "stop_instance")

    def test_stop_releases_only_compute_and_files_remain_available(self) -> None:
        instance = self.create_ready()
        initial_gpu = next(
            gpu["uuid"]
            for gpu in self.fixture.core.overview()["gpus"]
            if gpu["instance_id"] == instance["id"]
        )
        self.stop(instance["id"])
        stopped = self.fixture.core.scheduler.get_instance(instance["id"])
        self.assertEqual(stopped["status"], "STOPPED")
        self.assertEqual(stopped["storage_state"], "RETAINED")
        self.assertEqual(stopped["storage_allocation"]["state"], "RETAINED")
        self.assertIsNone(stopped["ssh"]["port"])
        connection = self.fixture.database.connect()
        try:
            self.assertEqual(
                connection.execute("SELECT COUNT(*) FROM gpu_claims").fetchone()[0],
                0,
            )
            self.assertEqual(
                connection.execute(
                    "SELECT COUNT(*) FROM allocation_ports"
                ).fetchone()[0],
                0,
            )
        finally:
            connection.close()
        released_gpu = next(
            gpu
            for gpu in self.fixture.core.overview()["gpus"]
            if gpu["uuid"] == initial_gpu
        )
        self.assertEqual(released_gpu["state"], "MINING")

        files = self.fixture.core.request_workspace_access(
            instance["id"], tool="files", public_key=SSH_KEY
        )
        access_command = self.fixture.core.claim_command("rig-a")
        self.assertEqual(access_command["kind"], "install_access_key")
        self.assertTrue(access_command["payload"]["storage_only_access"])
        with self.assertRaises(Exception):
            self.fixture.core.request_workspace_access(
                instance["id"], tool="terminal", public_key=SSH_KEY
            )

        # Two GPUs are occupied by another customer while the original
        # workspace remains readable without compute.
        other = self.fixture.core.scheduler.create_instance(
            {
                "name": "other",
                "image": "coresome/cuda-ubuntu:phase1",
                "gpu_count": 2,
                "vcpus": 8,
                "memory_mb": 16384,
                "disk_gb": 80,
                "ssh_public_key": SSH_KEY,
            }
        )
        self.assertNotEqual(other["id"], instance["id"])
        with self.assertRaises(NoCapacityError):
            self.fixture.core.request_start(instance["id"])
        still_stopped = self.fixture.core.scheduler.get_instance(instance["id"])
        self.assertEqual(still_stopped["status"], "STOPPED")
        self.assertEqual(still_stopped["storage_state"], "RETAINED")

    def test_failed_restart_releases_compute_without_destroying_storage(self) -> None:
        instance = self.create_ready("restart-safe")
        self.stop(instance["id"])
        restarted = self.fixture.core.request_start(instance["id"])
        self.assertEqual(restarted["status"], "STARTING")
        prepare = self.fixture.core.claim_command("rig-a")
        self.assertEqual(prepare["kind"], "prepare_gpus")
        self.fixture.core.command_result(
            "rig-a",
            prepare["id"],
            success=False,
            result={},
            error="simulated prepare failure",
        )
        release = self.fixture.core.claim_command("rig-a")
        self.assertEqual(release["kind"], "stop_instance")
        self.assertTrue(release["payload"]["release_compute"])
        self.fixture.core.command_result(
            "rig-a",
            release["id"],
            success=True,
            result={
                "stopped_at": time.time(),
                "mining_recovered": True,
                "latencies_s": {},
            },
            error=None,
        )
        recovered = self.fixture.core.scheduler.get_instance(instance["id"])
        self.assertEqual(recovered["status"], "STOPPED")
        self.assertEqual(recovered["storage_state"], "RETAINED")
        self.assertEqual(recovered["storage_allocation"]["state"], "RETAINED")


class PricingLifecycleV4Tests(unittest.TestCase):
    def test_stopped_cost_is_entire_reserved_ssd_only(self) -> None:
        snapshot = {
            "engine_version": 4,
            "pricing_version": 7,
            "policy_version": 3,
            "model": "NVIDIA GeForce RTX 4090",
            "currency": "USD",
            "snapshot_at": 1.0,
            "test_pricing": True,
            "units": {
                "gpu": "GPU-hour",
                "vcpu": "vCPU",
                "memory": "GiB",
                "storage": "GiB",
                "additional_storage": "GiB-month",
                "hours_per_day": 24,
                "days_per_month": 30,
                "hours_per_month": 720,
            },
            "rates": {
                "gpu_hour_usd": 0.35,
                "additional_storage_gib_month_usd": 0.03,
            },
            "standard_package": {
                "vcpus_per_gpu": 8,
                "nominal_vram_gib_per_gpu": 24,
                "ram_ratio_to_nominal_vram": 1.0,
                "ram_gib_per_gpu": 24,
                "included_storage_gib_per_gpu": 20,
            },
            "policy": {
                "gpu_rental_charged_while_stopped": False,
                "full_storage_billed_while_stopped": True,
            },
        }
        quote = quote_snapshot(snapshot, gpu_count=1, storage_gb=40)
        self.assertEqual(quote["engine_version"], 4)
        self.assertFalse(
            quote["policy"]["gpu_rental_charged_while_stopped"]
        )
        self.assertAlmostEqual(
            quote["stopped_totals"]["per_hour_usd"], 0.00166667, places=8
        )
        self.assertAlmostEqual(
            quote["stopped_totals"]["per_30d_usd"], 1.20, places=6
        )
        self.assertAlmostEqual(
            interval_cost(
                snapshot,
                charge_kind="STOPPED_STORAGE",
                seconds=3600,
                gpu_seconds=0,
                gpu_count=1,
                vcpus=8,
                memory_mb=24576,
                storage_gb=40,
            ),
            0.00166667,
            places=8,
        )
        for gib, month in ((20, 0.60), (100, 3.0), (200, 6.0), (500, 15.0)):
            value = quote_snapshot(snapshot, gpu_count=1, storage_gb=gib)
            self.assertAlmostEqual(
                value["stopped_totals"]["per_30d_usd"], month, places=6
            )

    def test_grandfathered_v3_snapshot_keeps_old_stop_terms(self) -> None:
        legacy = {
            "engine_version": 3,
            "pricing_version": 2,
            "policy_version": 1,
            "model": MODEL,
            "currency": "USD",
            "snapshot_at": 1.0,
            "test_pricing": True,
            "units": {
                "gpu": "GPU-hour",
                "vcpu": "vCPU",
                "memory": "GiB",
                "storage": "GiB",
                "additional_storage": "GiB-month",
                "hours_per_day": 24,
                "days_per_month": 30,
                "hours_per_month": 720,
            },
            "rates": {
                "gpu_hour_usd": 0.35,
                "additional_storage_gib_month_usd": 0.03,
            },
            "standard_package": {
                "vcpus_per_gpu": 8,
                "nominal_vram_gib_per_gpu": 24,
                "ram_ratio_to_nominal_vram": 1.0,
                "ram_gib_per_gpu": 24,
                "included_storage_gib_per_gpu": 20,
            },
            "policy": {
                "gpu_rental_charged_while_stopped": True,
                "additional_storage_billed_while_reserved": True,
            },
        }
        quote = quote_snapshot(legacy, gpu_count=1, storage_gb=40)
        self.assertEqual(quote["engine_version"], 3)
        self.assertTrue(
            quote["policy"]["gpu_rental_charged_while_stopped"]
        )
        self.assertAlmostEqual(
            quote["stopped_totals"]["per_hour_usd"], 0.35083333, places=8
        )


class HostModelCacheTests(unittest.TestCase):
    def manifest(self, payload: bytes) -> dict:
        return {
            "schema_version": 1,
            "cache_id": "test-model-7b",
            "model_id": "Example/Test-Model-7B",
            "visibility": "public",
            "requires_token": False,
            "revision": "a" * 40,
            "license": {
                "spdx": "Apache-2.0",
                "redistribution_allowed": True,
                "reviewed_by": "test",
            },
            "total_bytes": len(payload),
            "files": [
                {
                    "path": "model.safetensors",
                    "remote": "model.safetensors",
                    "size_bytes": len(payload),
                    "sha256": hashlib.sha256(payload).hexdigest(),
                }
            ],
        }

    def test_private_gated_wrong_hash_and_symlink_are_rejected(self) -> None:
        manifest = self.manifest(b"good")
        manifest["requires_token"] = True
        with self.assertRaises(ModelCacheError):
            validate_manifest(manifest, budget_bytes=1024)
        manifest = self.manifest(b"good")
        manifest["files"][0]["sha256"] = "0" * 64
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "model.safetensors").write_bytes(b"good")
            with self.assertRaises(ModelCacheError):
                validate_manifest(
                    manifest, budget_bytes=1024, cache_root=root, verify_full=True
                )
            (root / "model.safetensors").unlink()
            (root / "model.safetensors").symlink_to(root)
            manifest["files"][0]["sha256"] = hashlib.sha256(b"good").hexdigest()
            with self.assertRaises(ModelCacheError):
                validate_manifest(manifest, budget_bytes=1024, cache_root=root)

    def test_download_publication_verification_and_in_use_eviction(self) -> None:
        payload = b"verified public model bytes"
        manifest = self.manifest(payload)
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            manifests = root / "manifests"
            manifests.mkdir()
            cache_root = root / "cache"
            (manifests / "test.json").write_text(
                json.dumps(manifest), encoding="utf-8"
            )
            cache = HostModelCache(
                {
                    "model_cache_dir": str(cache_root),
                    "model_cache_manifest_dir": str(manifests),
                    "model_cache_budget_gib": 1,
                    "model_cache_min_free_gib": 0,
                    "model_cache_rate_mbps": 10000,
                }
            )

            def download(_manifest, _item, destination, progress):
                destination.parent.mkdir(parents=True, exist_ok=True)
                destination.write_bytes(payload)
                progress({"file": "model.safetensors", "bytes": len(payload)})

            with mock.patch.object(cache, "_download_file", side_effect=download):
                mounts = cache.ensure(["test-model-7b"])
            self.assertEqual(mounts[0]["destination"], "/opt/coresome/models/test-model-7b")
            revision = cache.revision_dir(manifest)
            self.assertFalse((revision / "model.safetensors").stat().st_mode & 0o222)
            verified = cache.verify(full=True)
            self.assertEqual(verified["entries"][0]["state"], "ready")
            self.assertTrue(verified["entries"][0]["full_checksum_verified"])

            refused = cache.evict(
                ["test-model-7b"], active_cache_ids={"test-model-7b"}
            )
            self.assertEqual(refused["removed"], [])
            self.assertEqual(refused["refused"][0]["reason"], "in_use")
            removed = cache.evict(["test-model-7b"], active_cache_ids=set())
            self.assertEqual(removed["removed"], ["test-model-7b"])

    def test_heartbeat_report_remains_responsive_during_download(self) -> None:
        payload = b"slow model"
        manifest = self.manifest(payload)
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            manifests = root / "manifests"
            manifests.mkdir()
            (manifests / "slow.json").write_text(
                json.dumps(manifest), encoding="utf-8"
            )
            cache = HostModelCache(
                {
                    "model_cache_dir": str(root / "cache"),
                    "model_cache_manifest_dir": str(manifests),
                    "model_cache_budget_gib": 1,
                    "model_cache_min_free_gib": 0,
                }
            )
            started = threading.Event()
            finish = threading.Event()
            failures: list[BaseException] = []

            def slow_download(_manifest, _item, destination, progress):
                destination.parent.mkdir(parents=True, exist_ok=True)
                destination.write_bytes(payload)
                progress({"file": "model.safetensors", "bytes": 1})
                started.set()
                finish.wait(timeout=5)
                progress({"file": "model.safetensors", "bytes": len(payload)})

            with mock.patch.object(cache, "_download_file", side_effect=slow_download):
                worker = threading.Thread(
                    target=lambda: _capture_exception(
                        lambda: cache.ensure(["test-model-7b"]), failures
                    ),
                    daemon=True,
                )
                worker.start()
                self.assertTrue(started.wait(timeout=2))
                begin = time.monotonic()
                report = cache.verify(full=False)
                elapsed = time.monotonic() - begin
                finish.set()
                worker.join(timeout=5)
            self.assertEqual(failures, [])
            self.assertLess(elapsed, 0.5)
            self.assertEqual(report["entries"][0]["state"], "missing")


class CommercialModelAndThemeTests(unittest.TestCase):
    def setUp(self) -> None:
        self.fixture = CommercialFixture()

    def tearDown(self) -> None:
        self.fixture.close()

    def test_model_first_recommendations_require_live_cache_then_deploy(self) -> None:
        model_id = "vllm-qwen2.5-7b-instruct"
        connection = self.fixture.service._connection()
        try:
            connection.execute(
                "UPDATE model_catalog SET qualification_state = 'qualified' WHERE id = ?",
                (model_id,),
            )
        finally:
            connection.close()
        without_cache = self.fixture.service.public_models()
        target = next(item for item in without_cache["models"] if item["id"] == model_id)
        self.assertFalse(target["deployable"])
        self.assertIn("cache", target["disabled_reason"].lower())

        self.fixture.infra.overview_data["hosts"][0]["model_cache"] = {
            "budget_bytes": 200 * 1024**3,
            "used_bytes": 15 * 1024**3,
            "free_bytes": 185 * 1024**3,
            "integrity_checked": "metadata",
            "entries": [
                {
                    "cache_id": "qwen2.5-7b-instruct",
                    "state": "ready",
                    "pinned": True,
                }
            ],
        }
        cached = self.fixture.service.public_models()
        target = next(item for item in cached["models"] if item["id"] == model_id)
        self.assertTrue(target["deployable"])
        self.assertEqual(target["cache_availability"], "pre_downloaded")
        self.assertTrue(target["configurations"])
        configuration = next(
            item for item in target["configurations"] if item["recommended"]
        )
        quote = self.fixture.service.pricing_quote(
            configuration["offer_id"],
            "vllm-cuda",
            gpu_count=configuration["gpu_count"],
            storage_gb=configuration["included_storage_gib"],
        )
        key = self.fixture.service.add_ssh_key(
            self.fixture.customer_auth,
            {
                "name": "model-first",
                "public_key": SSH_KEY,
            },
        )
        deployed = self.fixture.service.deploy_instance(
            self.fixture.customer_auth,
            {
                "name": "model-first-qwen",
                "offer_id": configuration["offer_id"],
                "template_id": "vllm-cuda",
                "model_id": model_id,
                "gpu_count": configuration["gpu_count"],
                "storage_gb": configuration["included_storage_gib"],
                "ssh_key_id": key["id"],
                "expected_pricing_version": quote["pricing_version"],
                "expected_policy_version": quote["policy_version"],
                "expected_hourly_usd": quote["totals"]["per_hour_usd"],
            },
            idempotency_key="model-first-deploy",
        )
        self.assertEqual(deployed["selected_model"]["id"], model_id)
        self.assertTrue(deployed["model_cache"]["pre_downloaded"])
        create_call = next(
            call for call in self.fixture.infra.calls if call[0] == "create"
        )
        self.assertEqual(
            create_call[1]["model_cache_ids"], ["qwen2.5-7b-instruct"]
        )
        self.assertEqual(create_call[1]["model_id"], model_id)
        self.assertEqual(create_call[1]["stop_mode"], "storage_only")

    def test_theme_preference_persists_and_reaches_workspace_grant(self) -> None:
        gateway = FakeGateway()
        self.fixture.service.gateway = gateway
        updated = self.fixture.service.update_preferences(
            self.fixture.customer_auth, {"theme": "light"}
        )
        self.assertEqual(updated["theme_preference"], "light")
        summary = self.fixture.service.account_summary(
            self.fixture.customer_auth
        )
        self.assertEqual(summary["user"]["theme_preference"], "light")
        offer = self.fixture.service.public_offers()["offers"][0]
        quote = self.fixture.service.pricing_quote(
            offer["id"], "comfyui-image", gpu_count=1, storage_gb=20
        )
        deployed = self.fixture.service.deploy_instance(
            self.fixture.customer_auth,
            {
                "name": "theme-instance",
                "offer_id": offer["id"],
                "template_id": "comfyui-image",
                "gpu_count": 1,
                "storage_gb": 20,
                "ssh_key_id": "",
                "expected_pricing_version": quote["pricing_version"],
                "expected_policy_version": quote["policy_version"],
                "expected_hourly_usd": quote["totals"]["per_hour_usd"],
            },
            idempotency_key="theme-deploy",
        )
        infra_id = next(iter(self.fixture.infra.instances))
        self.fixture.infra.make_ready(infra_id, gpu_seconds=5)
        self.fixture.service.create_workspace_grant(
            self.fixture.customer_auth,
            deployed["id"],
            {"tool": "terminal"},
        )
        self.assertEqual(gateway.grants[-1]["theme_preference"], "light")

    def test_stopped_storage_only_frees_commercial_compute_capacity(self) -> None:
        storage = 40 * 1024**3
        stopped = [
            {
                "host_id": "rig2",
                "status": "STOPPED",
                "stop_mode": "storage_only",
                "vcpus": 32,
                "memory_mb": 98304,
                "storage_bytes": storage,
            }
        ]
        self.assertEqual(
            CommercialService._active_instance_cpu_memory(stopped),
            {"rig2": (0, 0, storage)},
        )
        legacy = [{**stopped[0], "stop_mode": "retained_compute"}]
        self.assertEqual(
            CommercialService._active_instance_cpu_memory(legacy),
            {"rig2": (32, 98304, storage)},
        )


if __name__ == "__main__":
    unittest.main()
