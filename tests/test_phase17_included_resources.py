from __future__ import annotations

import json
import unittest

from commercial.pricing import interval_cost
from commercial.service import ServiceError
from coresome.included_resources import (
    GIB,
    RIG2_GPU_MODEL,
    SYSTEM_RAM_POLICY_KEY,
    allocatable_storage_bytes,
    included_system_ram_gib,
    workspace_gib_per_gpu,
)
from tests.test_commercial_platform import CommercialFixture


class Phase17IncludedResourcesTests(unittest.TestCase):
    def setUp(self) -> None:
        self.fixture = CommercialFixture()
        self.addCleanup(self.fixture.close)

    def test_share_includes_reserve_commitments_and_operating_margin(self) -> None:
        self.assertEqual(workspace_gib_per_gpu(allocatable_storage_bytes(
            2000 * GIB, 2000 * GIB, 0,
        ), 5), 320)
        self.assertEqual(workspace_gib_per_gpu(allocatable_storage_bytes(
            2000 * GIB, 1300 * GIB, 50 * GIB, 100 * GIB,
        ), 5), 150)
        self.assertEqual(allocatable_storage_bytes(2000 * GIB, 400 * GIB, 0), 0)

    def test_dynamic_quote_deploy_and_snapshot_preserve_earlier_billing(self) -> None:
        fixture = self.fixture
        service = fixture.service
        offer = next(offer for offer in service.public_offers()["offers"] if offer["deployable"])
        policy_date = "2026-01-01T00:00:00+00:00"
        old = service.pricing_quote(offer["id"], "pytorch-cuda", gpu_count=2, storage_gb=60)
        self.assertGreater(old["stopped_totals"]["per_hour_usd"], 0)

        service.config["included_resources_effective_at"] = policy_date
        storage = fixture.infra.overview_data["hosts"][0]["storage"]
        storage.update({
            "included_resources_effective_at": policy_date,
            "included_workspace_gib_per_gpu": 320,
            "included_allocatable_bytes": 960 * GIB,
            "included_eligible_gpu_uuids": [
                gpu["uuid"] for gpu in fixture.infra.overview_data["gpus"]
                if service._offer_gpu_available(gpu)
            ],
            "free_vcpus": 36,
            "free_memory_mb": 100 * 1024,
        })
        storage["included_workspace_gib_per_gpu"] = 0
        unavailable = next(item for item in service.public_offers()["offers"] if item["id"] == offer["id"])
        self.assertFalse(unavailable["deployable"])
        self.assertIn("filesystem reserve", unavailable["availability_reasons"][0])
        storage["included_workspace_gib_per_gpu"] = 320
        host = fixture.infra.overview_data["hosts"][0]
        host["model_cache"] = {"entries": [{"cache_id": "qwen3-14b-awq", "state": "ready"}]}
        connection = service._connection()
        try:
            connection.execute(
                "UPDATE model_configurations SET recommended_vcpus = 2, recommended_memory_mb = 8192 "
                "WHERE model_id = 'vllm-qwen3-14b-awq'"
            )
        finally:
            connection.close()
        models = service.public_models()["models"]
        qwen = next(model for model in models if model["id"] == "vllm-qwen3-14b-awq")
        self.assertTrue(qwen["configurations"])
        for configuration in qwen["configurations"]:
            self.assertEqual(configuration["included_vcpus"], configuration["gpu_count"] * 8)
            self.assertEqual(configuration["included_storage_gib"], configuration["gpu_count"] * 320)

        quote = service.pricing_quote(offer["id"], "pytorch-cuda", gpu_count=2, storage_gb=20)
        self.assertEqual(quote["configuration"]["vcpus"], 16)
        self.assertEqual(quote["configuration"]["memory_gib"], 48)
        self.assertEqual(quote["configuration"]["storage_gib"], 640)
        self.assertEqual(quote["configuration"]["additional_storage_gib"], 0)
        self.assertEqual(quote["stopped_totals"]["per_hour_usd"], 0)
        self.assertNotIn("additional_storage", {item["id"] for item in quote["components"]})
        for status in ("PROVISIONING", "STOPPED", "STARTING", "FAILED"):
            self.assertEqual(service._current_deployment_rates(quote, status)["per_hour_usd"], 0)
        self.assertGreater(service._current_deployment_rates(quote, "READY")["per_hour_usd"], 0)

        payload = {
            "name": "phase17-quote-test", "offer_id": offer["id"],
            "template_id": "pytorch-cuda", "gpu_count": 2,
            "expected_storage_gb": 640, "expected_quote_id": quote["quote_id"],
            "expected_pricing_version": quote["pricing_version"],
            "expected_policy_version": quote["policy_version"],
            "expected_hourly_usd": quote["totals"]["per_hour_usd"],
            "vcpus": 2, "memory_mb": 1024, "storage_gb": 20,
        }
        storage["included_workspace_gib_per_gpu"] = 319
        with self.assertRaises(ServiceError) as changed:
            service.deploy_instance(fixture.customer_auth, payload, idempotency_key="phase17-stale-quote")
        self.assertEqual(changed.exception.code, "RESOURCE_LIMIT_CHANGED")

        storage["included_workspace_gib_per_gpu"] = 320
        deployment = service.deploy_instance(fixture.customer_auth, payload, idempotency_key="phase17-valid-quote")
        self.assertEqual(deployment["resources"]["storage_gb"], 640)
        self.assertEqual(deployment["resources"]["vcpus"], 16)
        connection = service._connection()
        try:
            row = connection.execute(
                "SELECT pricing_json FROM deployments WHERE id = ?", (deployment["id"],)
            ).fetchone()
            snapshot = json.loads(row["pricing_json"])
        finally:
            connection.close()
        self.assertEqual(snapshot["workspace_capacity_bytes"], 640 * GIB)

        def charge(pricing: dict) -> float:
            return interval_cost(
                pricing, charge_kind="STOPPED_STORAGE", seconds=3600, gpu_seconds=0,
                gpu_count=2, vcpus=16, memory_mb=48 * 1024, storage_gb=640,
            )

        self.assertEqual(charge(snapshot), 0)
        self.assertGreater(charge(old), 0)

    def test_phase171_quote_signs_policy_and_host_specific_cpu(self) -> None:
        fixture = self.fixture
        service = fixture.service
        offer = next(offer for offer in service.public_offers()["offers"] if offer["deployable"])
        timestamp = "2026-01-01T00:00:00+00:00"
        service.config.update({
            "included_resources_effective_at": timestamp,
            "adaptive_cpu_effective_at": timestamp,
        })
        service._quote_signing_key = b"fixture-signing-material-only" * 2
        storage = fixture.infra.overview_data["hosts"][0]["storage"]
        storage.update({
            "included_resources_effective_at": timestamp,
            "adaptive_cpu_effective_at": timestamp,
            "included_vcpus_per_gpu": 7,
            "included_workspace_gib_per_gpu": 320,
            "included_allocatable_bytes": 960 * GIB,
            "included_eligible_gpu_uuids": [
                gpu["uuid"] for gpu in fixture.infra.overview_data["gpus"]
                if service._offer_gpu_available(gpu)
            ],
            "free_vcpus": 21,
            "free_memory_mb": 100 * 1024,
        })
        quote = service.pricing_quote(offer["id"], "pytorch-cuda", gpu_count=2, storage_gb=0)
        self.assertEqual(quote["configuration"]["vcpus"], 14)
        self.assertEqual(quote["configuration"]["memory_gib"], 48)
        self.assertEqual(quote["stopped_totals"]["per_hour_usd"], 0)
        self.assertEqual(len(quote["quote_signature"]), 64)
        payload = {
            "name": "phase171-signed", "offer_id": offer["id"],
            "template_id": "pytorch-cuda", "gpu_count": 2,
            "expected_storage_gb": 640, "expected_quote_id": quote["quote_id"],
            "expected_pricing_version": quote["pricing_version"],
            "expected_policy_version": quote["policy_version"],
            "expected_hourly_usd": quote["totals"]["per_hour_usd"],
            "quote_signature_expires_at": quote["signature_expires_at"],
        }
        with self.assertRaises(ServiceError) as changed:
            service.deploy_instance(fixture.customer_auth, payload | {
                "expected_quote_signature": "0" * 64,
            }, idempotency_key="phase171-tampered")
        self.assertEqual(changed.exception.code, "QUOTE_CHANGED")
        deployed = service.deploy_instance(fixture.customer_auth, payload | {
            "expected_quote_signature": quote["quote_signature"],
        }, idempotency_key="phase171-valid")
        self.assertEqual(deployed["resources"]["vcpus"], 14)

    def test_rig2_five_gpu_offer_and_quote_keep_ram_distinct_from_vram(self) -> None:
        fixture = self.fixture
        service = fixture.service
        overview = fixture.infra.overview_data
        timestamp = "2026-01-01T00:00:00+00:00"
        policy = {
            "included_resources_effective_at": timestamp,
            "adaptive_cpu_effective_at": timestamp,
        }
        service.config.update(policy)
        service._quote_signing_key = b"fixture-signing-material-only" * 2
        overview["instances"] = []
        for gpu in overview["gpus"]:
            gpu.update(state="MINING", commercial_qualified=True, instance_id=None)
        storage = overview["hosts"][0]["storage"]
        storage.update(policy | {
            "included_vcpus_per_gpu": 8,
            "included_workspace_gib_per_gpu": 320,
            "included_allocatable_bytes": 1600 * GIB,
            "included_eligible_gpu_uuids": [gpu["uuid"] for gpu in overview["gpus"]],
            "free_vcpus": 41,
            "free_memory_mb": 112253,
        })
        offer = service.public_offers()["offers"][0]
        self.assertEqual(offer["available_count"], 4)
        old = service.pricing_quote(offer["id"], "ubuntu-cuda", gpu_count=2, storage_gb=0)

        service.config[SYSTEM_RAM_POLICY_KEY] = timestamp
        self.assertEqual(service.public_offers()["fleet"]["available_gpu_count"], 0)
        storage[SYSTEM_RAM_POLICY_KEY] = timestamp
        offer = service.public_offers()["offers"][0]
        self.assertEqual(offer["available_count"], 5)
        self.assertEqual(offer["standard_package"]["nominal_vram_gib_per_gpu"], 24)
        self.assertEqual(offer["standard_package"]["ram_gib_per_gpu"], 20)
        self.assertEqual(included_system_ram_gib("another-host", RIG2_GPU_MODEL, 24564, True), 24)
        self.assertEqual(included_system_ram_gib("rig2", "NVIDIA GeForce RTX 5080", 16303, True), 16)

        quote = service.pricing_quote(offer["id"], "ubuntu-cuda", gpu_count=5, storage_gb=0)
        self.assertEqual(quote["configuration"]["vcpus"], 40)
        self.assertEqual(quote["configuration"]["memory_gib"], 100)
        self.assertEqual(quote["configuration"]["storage_gib"], 1600)
        self.assertEqual(quote["stopped_totals"]["per_hour_usd"], 0)
        self.assertEqual(old["configuration"]["memory_gib"], 48)
        self.assertEqual(len(quote["quote_signature"]), 64)
