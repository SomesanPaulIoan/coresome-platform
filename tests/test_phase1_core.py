from __future__ import annotations

import concurrent.futures
import ctypes
import errno
import json
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from coresome.common import utc_now
from coresome.core import CoreError, Orchestrator
from coresome.database import Database
from coresome.scheduler import ConflictError, NoCapacityError, SchedulingError
from coresome.state_machine import InvalidTransition, transition_gpu


ROOT = Path(__file__).resolve().parents[1]
MIGRATIONS = ROOT / "migrations"
SSH_KEY = "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAITestKeyForUnitTestsOnly test@coresome"


class CoreFixture:
    def __init__(self, quarantine: dict[str, str] | None = None) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.config = {
            "heartbeat_timeout_s": 60,
            "command_timeout_s": 120,
            "host_vcpu_reserve": 4,
            "host_memory_reserve_mb": 8192,
            "host_disk_reserve_gb": 50,
            "storage_infrastructure_reserve_gb": 50,
            "resource_fairness": {
                "gpu_proportional": True,
                "max_share_fraction": 1.0,
            },
            "quarantined_gpu_uuids": quarantine or {},
        }
        self.database = Database(
            Path(self.temporary.name) / "control.db", MIGRATIONS
        )
        self.database.migrate()
        self.core = Orchestrator(self.database, self.config)

    def close(self) -> None:
        self.temporary.cleanup()

    def add_host(
        self,
        host_id: str,
        uuid_model_prefix: str,
        count: int,
        *,
        mining: bool = True,
        location: str = "test",
    ) -> list[str]:
        token, _ = self.core.create_enrollment_token(
            host_id, host_id, location
        )
        fingerprint = ("%064x" % abs(hash(host_id)))[:64]
        self.core.complete_enrollment(
            host_id=host_id,
            token=token,
            cert_fingerprint=fingerprint,
            cert_pem="unused",
        )
        uuids = [
            f"GPU-{uuid_model_prefix}-{index:04d}-0000-000000000000"
            for index in range(1, count + 1)
        ]
        self.core.heartbeat(
            host_id,
            {
                "hostname": host_id,
                "agent_version": "test",
                "cpu_model": "test-cpu",
                "cpu_threads": 48,
                "memory_total_mb": 128000,
                "disk_total_gb": 2000,
                "disk_free_gb": 1800,
                "network": {"tailscale_ip": "100.64.0.1"},
                "instances": [],
                "gpus": [
                    {
                        "uuid": uuid,
                        "alias": f"{index:02x}",
                        "pci_bus_id": f"0000:{index:02x}:00.0",
                        "model": "Test GPU",
                        "vram_mb": 16000,
                        "driver_version": "580.0",
                        "temperature_c": 60,
                        "power_draw_w": 250,
                        "power_limit_w": 320,
                        "pcie_gen_current": 3,
                        "pcie_gen_max": 3,
                        "pcie_width_current": 16,
                        "pcie_width_max": 16,
                        "health": {"status": "ok", "detail": ""},
                        "mining_enabled": mining,
                        "mining_active": mining,
                        "hashrate_hs": 200e12,
                        "accepted_shares": 1,
                        "rejected_shares": 0,
                    }
                    for index, uuid in enumerate(uuids)
                ],
            },
        )
        return uuids

    def complete(self, host_id: str, kind: str, result: dict) -> str:
        command = self.core.claim_command(host_id)
        assert command is not None
        assert command["kind"] == kind, command
        self.core.command_result(
            host_id,
            command["id"],
            success=True,
            result=result,
            error=None,
        )
        return command["instance_id"]


class SchedulerAndLifecycleTests(unittest.TestCase):
    def setUp(self) -> None:
        self.fixture = CoreFixture()

    def tearDown(self) -> None:
        self.fixture.close()

    def request(self, **overrides):
        value = {
            "name": "test-instance",
            "image": "coresome/cuda-ubuntu:phase1",
            "gpu_count": 1,
            "vcpus": 4,
            "memory_mb": 8192,
            "disk_gb": 40,
            "ssh_public_key": SSH_KEY,
            "env": {"TEST": "1"},
        }
        value.update(overrides)
        return self.fixture.core.scheduler.create_instance(value)

    def test_registration_inventory_and_quarantine(self) -> None:
        self.fixture.add_host("rig-x", "11111111", 2)
        overview = self.fixture.core.overview()
        self.assertEqual(overview["summary"]["gpus_total"], 2)
        self.assertEqual(overview["summary"]["gpus_mining"], 2)
        self.assertTrue(all(g["commercial_qualified"] for g in overview["gpus"]))

    def test_heartbeat_recomputes_gpu_quarantine_and_records_transition(self) -> None:
        uuids = self.fixture.add_host("rig-q", "22222222", 2)
        target = uuids[0]

        def heartbeat_target(
            quarantine: dict[str, str], health_status: str = "warning"
        ) -> None:
            self.fixture.core.config["quarantined_gpu_uuids"] = quarantine
            gpus = []
            for gpu in self.fixture.core.overview()["gpus"]:
                gpus.append(
                    {
                        "uuid": gpu["uuid"],
                        "alias": gpu["alias"],
                        "pci_bus_id": gpu["pci_bus_id"],
                        "model": gpu["model"],
                        "vram_mb": gpu["vram_mb"],
                        "driver_version": "580.0",
                        "health": {
                            "status": (
                                health_status if gpu["uuid"] == target else "ok"
                            ),
                            "detail": (
                                "historical Remapped Rows uncorrectable counter=2"
                                if gpu["uuid"] == target
                                else ""
                            ),
                        },
                        "mining_enabled": True,
                        "mining_active": True,
                    }
                )
            self.fixture.core.heartbeat(
                "rig-q",
                {
                    "hostname": "rig-q",
                    "agent_version": "test",
                    "cpu_threads": 48,
                    "memory_total_mb": 128000,
                    "disk_total_gb": 2000,
                    "disk_free_gb": 1800,
                    "instances": [],
                    "gpus": gpus,
                    "local_claims": [],
                },
            )

        heartbeat_target({target: "hardware assessment required"})
        gpu = next(
            item
            for item in self.fixture.core.overview()["gpus"]
            if item["uuid"] == target
        )
        self.assertFalse(gpu["commercial_qualified"])
        self.assertEqual(
            gpu["qualification_reason"], "hardware assessment required"
        )

        heartbeat_target({})
        gpu = next(
            item
            for item in self.fixture.core.overview()["gpus"]
            if item["uuid"] == target
        )
        self.assertTrue(gpu["commercial_qualified"])
        self.assertIsNone(gpu["qualification_reason"])
        self.assertEqual(gpu["health_status"], "warning")
        connection = self.fixture.database.connect()
        try:
            events = connection.execute(
                """
                SELECT detail_json FROM system_events
                WHERE kind = 'gpu_commercial_qualification_changed'
                  AND gpu_uuid = ?
                ORDER BY id
                """,
                (target,),
            ).fetchall()
        finally:
            connection.close()
        self.assertEqual(len(events), 2)
        self.assertFalse(json.loads(events[0]["detail_json"])["new_commercial_qualified"])
        self.assertTrue(json.loads(events[1]["detail_json"])["new_commercial_qualified"])

    def test_atomic_idempotency_and_single_gpu_lifecycle(self) -> None:
        uuids = self.fixture.add_host("rig-a", "aaaa1111", 2)
        first = self.fixture.core.scheduler.create_instance(
            {
                "name": "single",
                "image": "coresome/cuda-ubuntu:phase1",
                "gpu_count": 1,
                "ssh_public_key": SSH_KEY,
                "idempotency_key": "same-request",
            }
        )
        second = self.fixture.core.scheduler.create_instance(
            {
                "name": "different-name",
                "image": "coresome/cuda-ubuntu:phase1",
                "gpu_count": 1,
                "ssh_public_key": SSH_KEY,
                "idempotency_key": "same-request",
            }
        )
        self.assertEqual(first["id"], second["id"])
        gpu = next(
            item
            for item in self.fixture.core.overview()["gpus"]
            if item["instance_id"] == first["id"]
        )
        self.assertEqual(gpu["state"], "RESERVED")
        with self.assertRaises(ConflictError):
            self.fixture.core.scheduler.create_instance(
                {
                    "name": "conflict",
                    "image": "coresome/cuda-ubuntu:phase1",
                    "gpu_count": 1,
                    "gpu_uuids": [gpu["uuid"]],
                    "ssh_public_key": SSH_KEY,
                }
            )
        prepare = self.fixture.core.claim_command("rig-a")
        self.assertEqual(prepare["kind"], "prepare_gpus")
        self.assertEqual(prepare["payload"]["gpu_uuids"], [gpu["uuid"]])
        self.fixture.core.command_result(
            "rig-a",
            prepare["id"],
            success=True,
            result={"prepared_at": utc_now(), "latencies_s": {}},
            error=None,
        )
        provision = self.fixture.core.claim_command("rig-a")
        self.assertEqual(provision["kind"], "provision_instance")
        ready_at = time.time()
        self.fixture.core.command_result(
            "rig-a",
            provision["id"],
            success=True,
            result={
                "ready_at": ready_at,
                "ssh_host": "100.64.0.1",
                "ssh_port": 22000,
                "container_name": "coresome-instance-test",
                "latencies_s": {},
            },
            error=None,
        )
        ready = self.fixture.core.scheduler.get_instance(first["id"])
        self.assertEqual(ready["status"], "READY")
        self.assertGreaterEqual(ready["billable_gpu_seconds"], 0)

        stopped = self.fixture.core.request_stop(first["id"])
        self.assertEqual(stopped["status"], "STOPPING")
        stop = self.fixture.core.claim_command("rig-a")
        stop_time = time.time() + 60
        self.fixture.core.command_result(
            "rig-a",
            stop["id"],
            success=True,
            result={
                "stopped_at": stop_time,
                "mining_recovered": True,
                "mining_started_by_gpu": {gpu["uuid"]: True},
                "latencies_s": {},
            },
            error=None,
        )
        stopped = self.fixture.core.scheduler.get_instance(first["id"])
        self.assertEqual(stopped["status"], "STOPPED")
        self.assertEqual(stopped["storage_state"], "RETAINED")
        self.assertEqual(stopped["storage_allocation"]["state"], "RETAINED")
        self.assertIsNone(stopped["ssh"]["port"])
        self.assertEqual(
            self.fixture.database.connect()
            .execute("SELECT COUNT(*) FROM gpu_claims")
            .fetchone()[0],
            0,
        )
        self.assertAlmostEqual(stopped["billable_gpu_seconds"], 60, delta=1)
        stopped_gpu = next(
            item
            for item in self.fixture.core.overview()["gpus"]
            if item["uuid"] == gpu["uuid"]
        )
        self.assertEqual(stopped_gpu["state"], "MINING")
        self.assertIsNone(stopped_gpu["instance_id"])

        restarted = self.fixture.core.request_start(first["id"])
        self.assertEqual(restarted["status"], "STARTING")
        prepare_again = self.fixture.core.claim_command("rig-a")
        self.assertEqual(prepare_again["kind"], "prepare_gpus")
        self.fixture.core.command_result(
            "rig-a",
            prepare_again["id"],
            success=True,
            result={"prepared_at": utc_now(), "latencies_s": {}},
            error=None,
        )
        provision_again = self.fixture.core.claim_command("rig-a")
        self.assertEqual(provision_again["kind"], "provision_instance")
        self.fixture.core.command_result(
            "rig-a",
            provision_again["id"],
            success=True,
            result={
                "ready_at": time.time() + 90,
                "ssh_host": "100.64.0.1",
                "ssh_port": 22001,
                "container_name": "coresome-instance-test",
                "latencies_s": {},
            },
            error=None,
        )
        self.assertEqual(
            self.fixture.core.scheduler.get_instance(first["id"])["status"],
            "READY",
        )
        self.fixture.core.request_terminate(first["id"])
        terminate = self.fixture.core.claim_command("rig-a")
        terminate_time = time.time() + 120
        self.fixture.core.command_result(
            "rig-a",
            terminate["id"],
            success=True,
            result={
                "terminated_at": terminate_time,
                "mining_recovered": True,
                "latencies_s": {},
            },
            error=None,
        )
        final = self.fixture.core.scheduler.get_instance(first["id"])
        self.assertEqual(final["status"], "TERMINATED")
        released = [
            g for g in self.fixture.core.overview()["gpus"] if g["uuid"] == gpu["uuid"]
        ][0]
        self.assertEqual(released["state"], "MINING")
        self.assertIsNone(released["instance_id"])

    def test_concurrent_claims_prevent_double_allocation(self) -> None:
        self.fixture.add_host("rig-race", "bbbb1111", 1)

        def allocate(index: int):
            return self.fixture.core.scheduler.create_instance(
                {
                    "name": f"race-{index}",
                    "image": "coresome/cuda-ubuntu:phase1",
                    "gpu_count": 1,
                    "ssh_public_key": SSH_KEY,
                    "idempotency_key": f"race-{index}",
                }
            )

        successes = []
        failures = []
        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
            futures = [pool.submit(allocate, index) for index in range(8)]
            for future in futures:
                try:
                    successes.append(future.result())
                except (NoCapacityError, ConflictError):
                    failures.append(True)
        self.assertEqual(len(successes), 1)
        self.assertEqual(len(failures), 7)
        claims = self.fixture.database.connect().execute(
            "SELECT COUNT(*) FROM gpu_claims"
        ).fetchone()[0]
        self.assertEqual(claims, 1)

    def test_fragmentation_prefers_smallest_fitting_group(self) -> None:
        small = self.fixture.add_host("rig-small", "cccc1111", 3)
        large = self.fixture.add_host("rig-large", "dddd1111", 6)
        instance = self.req1()
        selected = instance["gpus"][0]["host_id"]
        self.assertEqual(selected, "rig-small")

    def req1(self):
        return self.request(gpu_count=1)

    def test_supports_arbitrary_same_host_gpu_counts_without_six_gpu_cap(self) -> None:
        for index, count in enumerate(range(1, 9)):
            fixture = CoreFixture()
            try:
                fixture.add_host(f"rig-{count}", f"{index + 1:e}e111111"[:8].ljust(8, "0"), count)
                instance = fixture.core.scheduler.create_instance(
                    {
                        "name": f"size-{count}",
                        "image": "coresome/cuda-ubuntu:phase1",
                        "gpu_count": count,
                        "vcpus": count * 4,
                        "memory_mb": count * 8192,
                        "disk_gb": count * 40,
                        "ssh_public_key": SSH_KEY,
                    }
                )
                self.assertEqual(instance["gpu_count"], count)
                self.assertEqual(len(instance["gpus"]), count)
            finally:
                fixture.close()

    def test_administrator_max_gpu_policy_is_authoritative(self) -> None:
        uuids = self.fixture.add_host("rig-policy-limit", "f0f01111", 4)
        policy = self.fixture.core.standard_package_policy()
        self.fixture.core.update_standard_package_policy(
            {
                "vcpus_per_gpu": policy["vcpus_per_gpu"],
                "ram_ratio_to_nominal_vram": policy[
                    "ram_ratio_to_nominal_vram"
                ],
                "included_storage_gib_per_gpu": policy[
                    "included_storage_gib_per_gpu"
                ],
                "min_vcpus_per_gpu": policy["min_vcpus_per_gpu"],
                "min_memory_gib_per_gpu": policy[
                    "min_memory_gib_per_gpu"
                ],
                "max_gpus_per_allocation": 2,
            },
            actor="test-admin",
        )
        with self.assertRaisesRegex(SchedulingError, "between 1 and 2"):
            self.request(gpu_count=3, gpu_uuids=uuids[:3])
        self.fixture.core.update_standard_package_policy(
            {
                "vcpus_per_gpu": policy["vcpus_per_gpu"],
                "ram_ratio_to_nominal_vram": policy[
                    "ram_ratio_to_nominal_vram"
                ],
                "included_storage_gib_per_gpu": policy[
                    "included_storage_gib_per_gpu"
                ],
                "min_vcpus_per_gpu": policy["min_vcpus_per_gpu"],
                "min_memory_gib_per_gpu": policy[
                    "min_memory_gib_per_gpu"
                ],
                "max_gpus_per_allocation": 4,
            },
            actor="test-admin",
        )
        instance = self.request(gpu_count=4, gpu_uuids=uuids)
        self.assertEqual(instance["gpu_count"], 4)

    def test_resource_limits_reject_oversized_request(self) -> None:
        self.fixture.add_host("rig-small-resource", "eeee1111", 2)
        with self.assertRaises(NoCapacityError):
            self.request(vcpus=200, memory_mb=4096, disk_gb=10)
        with self.assertRaises(NoCapacityError):
            self.request(vcpus=4, memory_mb=200000, disk_gb=10)
        with self.assertRaises(NoCapacityError):
            self.request(vcpus=4, memory_mb=8192, disk_gb=5000)

    def test_customer_standard_package_allows_16_vcpu_for_two_gpus(self) -> None:
        uuids = self.fixture.add_host("rig-cpu-qual", "abab1111", 6)
        instance = self.request(
            owner="customer:test-account",
            gpu_count=2,
            gpu_uuids=uuids[:2],
            vcpus=16,
            memory_mb=32 * 1024,
            storage_gb=40,
        )
        self.assertEqual(instance["vcpus"], 16)
        self.assertEqual(instance["memory_mb"], 32 * 1024)
        self.assertEqual(instance["storage_bytes"], 40 * 1024**3)

    def test_customer_package_supports_capacity_balanced_resources(self) -> None:
        uuids = self.fixture.add_host("rig-package", "cdcd1111", 6)
        flex_uuids = self.fixture.add_host("rig-flex", "cece1111", 2)
        flexible = self.request(
            owner="customer:test-account",
            gpu_count=2,
            gpu_uuids=flex_uuids,
            vcpus=14,
            memory_mb=28 * 1024,
            storage_gb=40,
        )
        self.assertEqual(flexible["vcpus"], 14)
        self.assertEqual(flexible["memory_mb"], 28 * 1024)
        with self.assertRaisesRegex(SchedulingError, "between 4 and 16"):
            self.request(
                owner="customer:test-account",
                gpu_count=2,
                preferred_host="rig-package",
                vcpus=3,
                memory_mb=16 * 1024,
                storage_gb=40,
            )
        with self.assertRaisesRegex(SchedulingError, "includes at least 40 GiB"):
            self.request(
                owner="customer:test-account",
                gpu_count=2,
                preferred_host="rig-package",
                vcpus=12,
                memory_mb=16 * 1024,
                storage_gb=39,
            )
        with self.assertRaises(NoCapacityError):
            self.request(
                owner="customer:test-account",
                gpu_count=6,
                vcpus=48,
                memory_mb=96 * 1024,
                storage_gb=120,
            )
        full_host = self.request(
            owner="customer:test-account",
            gpu_count=6,
            gpu_uuids=uuids,
            vcpus=42,
            memory_mb=72 * 1024,
            storage_gb=120,
        )
        self.assertEqual(len(full_host["gpus"]), 6)

    def test_scheduler_revalidates_template_qualification_contract(self) -> None:
        self.fixture.add_host("template-rig", "template", 2)
        contract = {
            "qualification_id": "qual-template",
            "template_id": "pytorch-cuda",
            "template_version": "phase1",
            "cuda_version": "12.8",
            "image": "coresome/pytorch-cuda:phase2b2",
            "gpu_model": "Test GPU",
            "gpu_count": 1,
            "driver_min": "580.0.0",
            "driver_max_exclusive": "581.0.0",
            "image_digest": None,
            "allow_shared_pcie": True,
            "allow_shared_iommu": True,
        }
        request = {
            "name": "qualified-template",
            "image": "coresome/pytorch-cuda:phase2b2",
            "gpu_count": 1,
            "ssh_public_key": SSH_KEY,
            "idempotency_key": "qualified-template",
            "template_qualification": contract,
        }
        created = self.fixture.core.scheduler.create_instance(request)
        connection = self.fixture.database.connect()
        try:
            stored = connection.execute(
                """
                SELECT template_qualification_json
                FROM allocations WHERE instance_id = ?
                """,
                (created["id"],),
            ).fetchone()
            self.assertEqual(
                json.loads(stored[0])["qualification_id"], "qual-template"
            )
            before = connection.execute(
                "SELECT count(*) FROM allocations"
            ).fetchone()[0]
        finally:
            connection.close()

        invalid = {
            **request,
            "name": "unqualified-driver",
            "idempotency_key": "unqualified-driver",
            "template_qualification": {
                **contract,
                "qualification_id": "qual-wrong-driver",
                "driver_min": "590.0.0",
            },
        }
        with self.assertRaises(SchedulingError) as raised:
            self.fixture.core.scheduler.create_instance(invalid)
        self.assertIn("qualified template range", str(raised.exception))
        connection = self.fixture.database.connect()
        try:
            after = connection.execute(
                "SELECT count(*) FROM allocations"
            ).fetchone()[0]
        finally:
            connection.close()
        self.assertEqual(after, before)

        signed_invalid = {
            **request,
            "name": "signed-tag-invalid",
            "idempotency_key": "signed-tag-invalid",
            "template_qualification": {
                **contract,
                "signature_required": True,
                "sbom_required": True,
                "image_digest": "sha256:" + "a" * 64,
            },
        }
        with self.assertRaisesRegex(
            SchedulingError, "immutable registry digest"
        ):
            self.fixture.core.scheduler.create_instance(signed_invalid)

        registry_digest = "sha256:" + "b" * 64
        local_image_id = "sha256:" + "c" * 64
        signed_image = (
            "100.106.202.56:9500/coresome/pytorch-cuda@" + registry_digest
        )
        signed_request = {
            **request,
            "name": "signed-digest-valid",
            "idempotency_key": "signed-digest-valid",
            "image": signed_image,
            "template_qualification": {
                **contract,
                "image": signed_image,
                "registry_digest": registry_digest,
                "image_digest": local_image_id,
                "signature_required": True,
                "sbom_required": True,
            },
        }
        self.fixture.core.scheduler.create_instance(signed_request)
        signed_wrong_registry = {
            **signed_request,
            "name": "signed-wrong-registry",
            "idempotency_key": "signed-wrong-registry",
            "template_qualification": {
                **signed_request["template_qualification"],
                "registry_digest": "sha256:" + "e" * 64,
            },
        }
        with self.assertRaisesRegex(
            SchedulingError, "registry digest does not match"
        ):
            self.fixture.core.scheduler.create_instance(signed_wrong_registry)

    def test_scheduler_rejects_cross_numa_qualified_placement(self) -> None:
        uuids = self.fixture.add_host("numa-rig", "numa", 2)
        connection = self.fixture.database.connect()
        try:
            for index, gpu_uuid in enumerate(uuids):
                connection.execute(
                    "UPDATE gpus SET topology_json = ? WHERE gpu_uuid = ?",
                    (json.dumps({"numa_node": index}), gpu_uuid),
                )
        finally:
            connection.close()
        contract = {
            "qualification_id": "qual-numa",
            "template_id": "pytorch-cuda",
            "template_version": "phase2b2",
            "cuda_version": "12.8",
            "image": "coresome/pytorch-cuda:phase2b2",
            "image_digest": None,
            "gpu_model": "Test GPU",
            "gpu_count": 2,
            "driver_min": "580.0.0",
            "driver_max_exclusive": "581.0.0",
            "allow_shared_pcie": True,
            "allow_shared_iommu": True,
            "require_same_numa": True,
        }
        request = {
            "name": "cross-numa",
            "image": "coresome/pytorch-cuda:phase2b2",
            "gpu_count": 2,
            "gpu_uuids": uuids,
            "preferred_host": "numa-rig",
            "same_model_only": True,
            "ssh_public_key": SSH_KEY,
            "idempotency_key": "cross-numa",
            "template_qualification": contract,
        }
        with self.assertRaisesRegex(SchedulingError, "one NUMA node"):
            self.fixture.core.scheduler.create_instance(request)

    def test_retained_workspace_starts_on_available_qualified_numa_node(self) -> None:
        host = "numa-restart"
        uuids = self.fixture.add_host(host, "numa", 4)
        original_gpus = uuids[1:3]
        connection = self.fixture.database.connect()
        try:
            for gpu_uuid, node in zip(uuids, (0, 1, 1, 2)):
                connection.execute(
                    "UPDATE gpus SET topology_json = ? WHERE gpu_uuid = ?",
                    (json.dumps({"numa_node": node}), gpu_uuid),
                )
        finally:
            connection.close()

        image = "coresome/pytorch-cuda:phase2b2"
        instance = self.request(
            image=image, gpu_count=2, gpu_uuids=original_gpus, preferred_host=host,
            same_model_only=True, stop_mode="storage_only",
            template_qualification={
                "qualification_id": "qual-numa-restart", "template_id": "pytorch-cuda",
                "template_version": "phase2b2", "cuda_version": "12.8", "image": image,
                "image_digest": None, "gpu_model": "Test GPU", "gpu_count": 2,
                "driver_min": "580.0.0", "driver_max_exclusive": "581.0.0",
                "allow_shared_pcie": True, "allow_shared_iommu": True, "require_same_numa": True,
            },
        )
        self.fixture.complete(host, "prepare_gpus", {"prepared_at": utc_now(), "latencies_s": {}})
        self.fixture.complete(host, "provision_instance", {
            "ready_at": utc_now(), "ssh_host": "100.64.0.1", "ssh_port": 22000,
            "container_name": "coresome-instance-numa-test", "latencies_s": {},
        })
        self.fixture.core.request_stop(instance["id"])
        self.fixture.complete(host, "stop_instance", {
            "stopped_at": utc_now(), "mining_recovered": True, "latencies_s": {},
            "mining_started_by_gpu": dict.fromkeys(original_gpus, True),
        })
        stopped = self.fixture.core.scheduler.get_instance(instance["id"])
        self.assertEqual(stopped["storage_allocation"]["state"], "RETAINED")
        restarted = self.fixture.core.request_start(instance["id"])
        self.assertEqual(restarted["status"], "STARTING")
        self.assertEqual(restarted["storage_allocation"]["state"], "ACTIVE")
        self.assertEqual(restarted["storage_allocation"]["id"], stopped["storage_allocation"]["id"])
        self.assertEqual({gpu["gpu_uuid"] for gpu in restarted["gpus"]}, set(original_gpus))
        prepare = self.fixture.core.claim_command(host)
        self.assertEqual(prepare["kind"], "prepare_gpus")
        self.assertEqual(set(prepare["payload"]["gpu_uuids"]), set(original_gpus))

    def test_standard_package_policy_update_recomputes_rentable_capacity(self) -> None:
        self.fixture.add_host("rig-policy", "efef1111", 6)
        initial = self.fixture.core.standard_package_policy()
        self.assertEqual(initial["vcpus_per_gpu"], 8)
        updated = self.fixture.core.update_standard_package_policy(
            {
                "vcpus_per_gpu": 10,
                "ram_ratio_to_nominal_vram": 1.0,
                "included_storage_gib_per_gpu": 20,
            },
            actor="test",
        )
        self.assertEqual(updated["policy_version"], initial["policy_version"] + 1)
        with self.assertRaises(NoCapacityError):
            self.request(
                owner="customer:test-account",
                gpu_count=5,
                vcpus=50,
                memory_mb=80 * 1024,
                storage_gb=100,
            )

    def test_storage_fair_share_matches_150_300_450_example(self) -> None:
        for requested_gpus, accepted_gb, rejected_gb in (
            (1, 150, 151),
            (2, 300, 301),
            (3, 450, 451),
        ):
            for storage_gb, should_succeed in (
                (accepted_gb, True),
                (rejected_gb, False),
            ):
                fixture = CoreFixture()
                try:
                    fixture.add_host(
                        "rig-storage", "5a5a1111", 3
                    )
                    # 500 GiB physical free minus 50 GiB infrastructure
                    # reserve leaves 450 GiB for three GPU fair shares.
                    fixture.core.heartbeat(
                        "rig-storage",
                        {
                            "hostname": "rig-storage",
                            "agent_version": "test",
                            "cpu_threads": 48,
                            "memory_total_mb": 128000,
                            "disk_total_gb": 2000,
                            "disk_free_gb": 500,
                            "network": {"tailscale_ip": "100.64.0.2"},
                            "instances": [],
                            "gpus": [
                                {
                                    "uuid": gpu["uuid"],
                                    "alias": gpu["alias"],
                                    "pci_bus_id": gpu["pci_bus_id"],
                                    "model": gpu["model"],
                                    "vram_mb": gpu["vram_mb"],
                                    "health": {"status": "ok"},
                                    "mining_enabled": True,
                                    "mining_active": True,
                                }
                                for gpu in fixture.core.overview()["gpus"]
                            ],
                        },
                    )
                    payload = {
                        "name": f"storage-{requested_gpus}-{storage_gb}",
                        "image": "coresome/cuda-ubuntu:phase1",
                        "gpu_count": requested_gpus,
                        "storage_gb": storage_gb,
                        "vcpus": requested_gpus * 2,
                        "memory_mb": requested_gpus * 2048,
                        "ssh_public_key": SSH_KEY,
                    }
                    if should_succeed:
                        instance = fixture.core.scheduler.create_instance(payload)
                        self.assertEqual(
                            instance["storage_bytes"],
                            storage_gb * 1024**3,
                        )
                    else:
                        with self.assertRaises(NoCapacityError):
                            fixture.core.scheduler.create_instance(payload)
                finally:
                    fixture.close()

    def test_cpu_and_ram_follow_same_proportional_fairness(self) -> None:
        self.fixture.add_host("rig-compute", "6b6b1111", 3)
        with self.assertRaises(NoCapacityError):
            self.request(
                gpu_count=1,
                vcpus=15,
                memory_mb=2048,
                storage_gb=10,
            )
        accepted = self.request(
            gpu_count=1,
            vcpus=14,
            memory_mb=2048,
            storage_gb=10,
        )
        self.assertEqual(accepted["vcpus"], 14)

    def test_shared_iommu_group_is_topology_not_disqualification(self) -> None:
        uuids = self.fixture.add_host("rig-shared", "7c7c1111", 2)
        gpus = self.fixture.core.overview()["gpus"]
        payload_gpus = []
        for gpu in gpus:
            payload_gpus.append(
                {
                    "uuid": gpu["uuid"],
                    "alias": gpu["alias"],
                    "pci_bus_id": gpu["pci_bus_id"],
                    "model": gpu["model"],
                    "vram_mb": gpu["vram_mb"],
                    "health": {"status": "ok"},
                    "mining_enabled": True,
                    "mining_active": True,
                    "topology": {
                        "bdf": gpu["pci_bus_id"],
                        "numa_node": 0,
                        "pcie_parent": "0000:40:03.1",
                        "pcie_root_port": "0000:40:01.1",
                        "iommu_group": 42,
                        "shares_pcie_parent_with_gpus": True,
                        "shares_iommu_group_with_gpus": True,
                    },
                }
            )
        self.fixture.core.heartbeat(
            "rig-shared",
            {
                "hostname": "rig-shared",
                "agent_version": "test",
                "cpu_threads": 48,
                "memory_total_mb": 128000,
                "disk_total_gb": 2000,
                "disk_free_gb": 1800,
                "network": {"tailscale_ip": "100.64.0.7"},
                "instances": [],
                "gpus": payload_gpus,
                "topology": {
                    "shared_iommu_groups": ["42"],
                    "shared_pcie_parents": ["0000:40:03.1"],
                },
            },
        )
        overview = self.fixture.core.overview()
        self.assertTrue(
            all(gpu["topology"]["iommu_group"] == 42 for gpu in overview["gpus"])
        )
        self.assertTrue(all(gpu["commercial_qualified"] for gpu in overview["gpus"]))
        instance = self.request(gpu_count=2, vcpus=4, memory_mb=4096, storage_gb=20)
        self.assertEqual(len(instance["gpus"]), 2)

    def test_provisioning_failure_has_no_billable_usage(self) -> None:
        self.fixture.add_host("rig-fail", "ffff1111", 1)
        instance = self.request()
        prepare = self.fixture.core.claim_command("rig-fail")
        self.fixture.core.command_result(
            "rig-fail",
            prepare["id"],
            success=True,
            result={"prepared_at": utc_now(), "latencies_s": {}},
            error=None,
        )
        provision = self.fixture.core.claim_command("rig-fail")
        self.fixture.core.command_result(
            "rig-fail",
            provision["id"],
            success=False,
            result={},
            error="image pull failed",
        )
        final = self.fixture.core.scheduler.get_instance(instance["id"])
        self.assertEqual(final["status"], "FAILED")
        self.assertEqual(final["billable_gpu_seconds"], 0)

    def test_illegal_state_transition_is_rejected(self) -> None:
        self.fixture.add_host("rig-state", "abcd1111", 1)
        connection = self.fixture.database.connect()
        gpu_uuid = connection.execute("SELECT gpu_uuid FROM gpus").fetchone()[0]
        connection.execute("BEGIN IMMEDIATE")
        transition_gpu(
            connection,
            gpu_uuid,
            "RESERVED",
            reason="test",
            actor="test",
        )
        with self.assertRaises(InvalidTransition):
            transition_gpu(
                connection,
                gpu_uuid,
                "RENTED",
                reason="illegal",
                actor="test",
            )
        connection.execute("ROLLBACK")
        connection.close()


class Phase1IndependenceInvariantTests(unittest.TestCase):
    QUARANTINED = {
        "GPU-4d894d9b-859c-f833-0513-6f42e8c491be": "historical Remapped Rows counter"
    }

    def test_four_gpu_rig2_leaves_quarantined_fifth_mining(self) -> None:
        fixture = CoreFixture(self.QUARANTINED)
        try:
            uuids = [
                "GPU-1ec8e934-9f53-ad06-d20c-20b151963b46",
                "GPU-4d894d9b-859c-f833-0513-6f42e8c491be",
                "GPU-26bda789-6e57-3c63-21b5-e09b564a35ca",
                "GPU-06177836-e3bb-94f3-4a27-93c4de292fe6",
                "GPU-95d7455c-26bc-cbc8-90e6-0c6f79355311",
            ]
            fixture.add_host("rig2", "placeholder", 0)
            # Replace the empty registration with the exact Rig 2 UUIDs.
            fingerprint = ("%064x" % abs(hash("rig2")))[:64]
            fixture.core.heartbeat(
                "rig2",
                {
                    "hostname": "rig2",
                    "agent_version": "test",
                    "cpu_threads": 48,
                    "memory_total_mb": 128000,
                    "disk_total_gb": 2000,
                    "disk_free_gb": 1800,
                    "network": {"tailscale_ip": "100.106.202.56"},
                    "instances": [],
                    "gpus": [
                        {
                            "uuid": uuid,
                            "alias": f"{index:02x}",
                            "pci_bus_id": f"0000:{index:02x}:00.0",
                            "model": "RTX 4090",
                            "vram_mb": 24564,
                            "health": {"status": "ok", "detail": ""},
                            "mining_enabled": True,
                            "mining_active": True,
                            "hashrate_hs": 300e12,
                        }
                        for index, uuid in enumerate(uuids, 1)
                    ],
                },
            )
            instance = fixture.core.scheduler.create_instance(
                {
                    "name": "rig2-four-gpu",
                    "image": "coresome/pytorch-cuda:phase1",
                    "gpu_count": 4,
                    "ssh_public_key": SSH_KEY,
                    "idempotency_key": "rig2-four-gpu",
                }
            )
            reserved = {gpu["gpu_uuid"] for gpu in instance["gpus"]}
            fifth = "GPU-4d894d9b-859c-f833-0513-6f42e8c491be"
            self.assertEqual(len(reserved), 4)
            self.assertNotIn(fifth, reserved)
            command = fixture.core.claim_command("rig2")
            self.assertEqual(
                set(command["payload"]["gpu_uuids"]), reserved
            )
            overview = fixture.core.overview()
            fifth_state = next(g for g in overview["gpus"] if g["uuid"] == fifth)
            self.assertEqual(fifth_state["state"], "MINING")
            self.assertFalse(fifth_state["commercial_qualified"])
            self.assertIsNone(fifth_state["instance_id"])
        finally:
            fixture.close()

    def test_two_concurrent_customers_get_disjoint_gpus_and_fifth_mines(self) -> None:
        fixture = CoreFixture(self.QUARANTINED)
        try:
            uuids = [
                "GPU-1ec8e934-9f53-ad06-d20c-20b151963b46",
                "GPU-4d894d9b-859c-f833-0513-6f42e8c491be",
                "GPU-26bda789-6e57-3c63-21b5-e09b564a35ca",
                "GPU-06177836-e3bb-94f3-4a27-93c4de292fe6",
                "GPU-95d7455c-26bc-cbc8-90e6-0c6f79355311",
            ]
            # Register without the fixture's synthetic GPU prefix.
            token, _ = fixture.core.create_enrollment_token("rig2", "Rig 2", "test")
            fixture.core.complete_enrollment(
                host_id="rig2",
                token=token,
                cert_fingerprint="c" * 64,
                cert_pem="unused",
            )
            fixture.core.heartbeat(
                "rig2",
                {
                    "hostname": "rig2",
                    "agent_version": "test",
                    "cpu_threads": 48,
                    "memory_total_mb": 128000,
                    "disk_total_gb": 2000,
                    "disk_free_gb": 1800,
                    "network": {"tailscale_ip": "100.106.202.56"},
                    "instances": [],
                    "gpus": [
                        {
                            "uuid": uuid,
                            "alias": f"{index:02x}",
                            "pci_bus_id": f"0000:{index:02x}:00.0",
                            "model": "RTX 4090",
                            "vram_mb": 24564,
                            "health": {"status": "ok"},
                            "mining_enabled": True,
                            "mining_active": True,
                            "hashrate_hs": 300e12,
                        }
                        for index, uuid in enumerate(uuids, 1)
                    ],
                },
            )
            first = fixture.core.scheduler.create_instance(
                {
                    "name": "customer-a",
                    "image": "coresome/cuda-ubuntu:phase1",
                    "gpu_count": 2,
                    "vcpus": 6,
                    "memory_mb": 12000,
                    "disk_gb": 60,
                    "ssh_public_key": SSH_KEY,
                    "idempotency_key": "customer-a",
                }
            )
            second = fixture.core.scheduler.create_instance(
                {
                    "name": "customer-b",
                    "image": "coresome/cuda-ubuntu:phase1",
                    "gpu_count": 2,
                    "vcpus": 6,
                    "memory_mb": 12000,
                    "disk_gb": 60,
                    "ssh_public_key": SSH_KEY,
                    "idempotency_key": "customer-b",
                }
            )
            set_a = {gpu["gpu_uuid"] for gpu in first["gpus"]}
            set_b = {gpu["gpu_uuid"] for gpu in second["gpus"]}
            self.assertEqual(len(set_a), 2)
            self.assertEqual(len(set_b), 2)
            self.assertTrue(set_a.isdisjoint(set_b))
            self.assertNotIn("GPU-4d894d9b-859c-f833-0513-6f42e8c491be", set_a | set_b)
            states = {gpu["uuid"]: gpu for gpu in fixture.core.overview()["gpus"]}
            fifth = states["GPU-4d894d9b-859c-f833-0513-6f42e8c491be"]
            self.assertEqual(fifth["state"], "MINING")
            self.assertIsNone(fifth["instance_id"])
        finally:
            fixture.close()


class StaticIndependenceTests(unittest.TestCase):
    def test_cli_preserves_explicit_gpu_uuid_arguments(self) -> None:
        from coresome.cli import build_parser

        args = build_parser().parse_args(
            [
                "create",
                "--name",
                "explicit-gpu",
                "--image",
                "coresome/cuda-ubuntu:phase1",
                "--gpu-count",
                "2",
                "--ssh-key-file",
                "key.pub",
                "--gpu-uuid",
                "GPU-1111",
                "--gpu-uuid",
                "GPU-2222",
            ]
        )
        self.assertEqual(args.gpu_uuids, ["GPU-1111", "GPU-2222"])

    def test_normal_lifecycle_never_restarts_host_or_daemon(self) -> None:
        source = "\n".join(
            (ROOT / relative).read_text(encoding="utf-8")
            for relative in (
                "coresome/agent.py",
                "coresome/workloads.py",
                "coresome/core.py",
            )
        )
        for forbidden in (
            "systemctl restart docker",
            "systemctl restart nvidia",
            "systemctl restart tailscale",
            "modprobe",
            "systemctl reboot",
            "shutdown -r",
        ):
            self.assertNotIn(forbidden, source)

    def test_generated_customer_container_has_exact_gpu_set_and_no_host_mounts(self) -> None:
        fixture = CoreFixture()
        try:
            fixture.add_host("rig-static", "12345678", 2)
            state = fixture.core  # only to keep fixture alive
            from coresome.state import AgentState
            from coresome.workloads import InstancesManager

            agent_state = AgentState(
                Path(fixture.temporary.name) / "agent-state.json"
            )
            config = {
                "tailscale_ip": "100.64.0.2",
                "instances_dir": str(
                    Path(fixture.temporary.name) / "instances"
                ),
            }
            manager = InstancesManager(config, agent_state)
            spec = {
                "instance_id": "inst-aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee",
                "allocation_id": "alloc-test",
                "fence_token": "fence",
                "image": "coresome/cuda-ubuntu:phase1",
                "image_id": "sha256:" + "a" * 64,
                "gpu_uuids": ["GPU-1111", "GPU-2222"],
                "vcpus": 8,
                "memory_mb": 16000,
                "disk_gb": 80,
                "ssh_public_key": SSH_KEY,
                "env": {"HELLO": "world"},
                "paths": {
                    "runtime_dir": "/tmp/runtime",
                    "workspace_mount": "/tmp/workspace",
                },
            }
            args = manager._container_run_args(
                spec, "coresome-instance-test", 22001
            )
            device_indexes = [
                index for index, value in enumerate(args) if value == "--device"
            ]
            self.assertEqual(
                [args[index + 1] for index in device_indexes],
                ["nvidia.com/gpu=GPU-1111", "nvidia.com/gpu=GPU-2222"],
            )
            self.assertNotIn("--gpus", args)
            self.assertNotIn("--runtime=nvidia", args)
            self.assertNotIn("nvidia.com/gpu=all", args)
            self.assertNotIn("--privileged", args)
            self.assertNotIn("/var/run/docker.sock", " ".join(args))
            self.assertNotIn("--network=host", args)
            self.assertNotIn("host", args[args.index("--network") + 1])
            self.assertNotIn("type=bind,src=/,", " ".join(args))
            self.assertIn("--read-only", args)
            self.assertIn("seccomp=builtin", args)
            self.assertIn("apparmor=docker-default", args)
            self.assertIn("no-new-privileges=true", args)
            self.assertIn("private", args[args.index("--ipc") + 1])
            self.assertIn("private", args[args.index("--cgroupns") + 1])
            self.assertNotIn("AUDIT_WRITE", args)
            self.assertIn("sha256:" + "a" * 64, args)
            self.assertIn("HF_HOME=/workspace/.cache/huggingface", args)
            self.assertIn("VLLM_NO_USAGE_STATS=1", args)
        finally:
            fixture.close()

    def test_ssh_audit_compat_shim_preserves_minimal_capabilities(self) -> None:
        from coresome import workloads

        self.assertNotIn("AUDIT_WRITE", workloads.CONTAINER_CAPABILITIES)
        self.assertEqual(workloads.CONTAINER_SECURITY_PROFILE, "v3")
        self.assertIn(
            "exec /usr/bin/python3 -I /run/coresome/runtime_supervisor.py",
            workloads.ENTRYPOINT,
        )
        supervisor = (
            Path(workloads.__file__).with_name("runtime_supervisor.py")
        ).read_text(encoding="utf-8")
        self.assertIn(
            'LD_PRELOAD": "/run/coresome/sshd-audit-compat.so',
            supervisor,
        )
        self.assertIn("DisableForwarding=yes", supervisor)
        self.assertIn("ForceCommand=/run/coresome/ssh-session.sh", supervisor)
        self.assertIn('"--allow-root"', supervisor)
        self.assertIn("unset LD_PRELOAD", workloads.SSH_SESSION_WRAPPER)
        self.assertIn("cd /workspace", workloads.SSH_SESSION_WRAPPER)
        shim = Path(workloads.__file__).with_name("sshd_audit_compat.so")
        self.assertTrue(shim.is_file())
        library = ctypes.CDLL(str(shim), use_errno=True)
        ctypes.set_errno(0)
        result = library.audit_open()
        self.assertEqual(result, -1)
        self.assertEqual(ctypes.get_errno(), errno.EPROTONOSUPPORT)

    def test_prepare_runtime_v3_and_authenticated_ssh_probe(self) -> None:
        from coresome.state import AgentState
        from coresome import workloads
        from coresome.workloads import InstancesManager, WorkloadError

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            runtime = root / "runtime"
            paths = {
                "runtime_dir": str(runtime),
                "workspace_mount": str(root / "workspace"),
            }
            manager = InstancesManager(
                {
                    "tailscale_ip": "100.64.0.2",
                    "instances_dir": str(root / "instances"),
                },
                AgentState(root / "state.json"),
            )
            fingerprint = manager._prepare_runtime(
                paths,
                SSH_KEY,
                {"CUSTOM_VALUE": "inside"},
                "inst-ssh-profile",
            )
            self.assertTrue(fingerprint.startswith("SHA256:"))
            host_key = runtime / "ssh_host_ed25519_key"
            original_host_key = host_key.read_bytes()
            self.assertEqual(
                manager._prepare_runtime(
                    paths,
                    SSH_KEY,
                    {"CUSTOM_VALUE": "inside"},
                    "inst-ssh-profile",
                ),
                fingerprint,
            )
            self.assertEqual(host_key.read_bytes(), original_host_key)
            spec = {
                "runtime_ssh_profile_version": "v3",
                "paths": paths,
            }
            manager._verify_runtime_ssh_profile(spec)
            authorized = runtime / "authorized_keys"
            original = authorized.read_bytes()
            self.assertIn(SSH_KEY.encode(), original)

            captured: list[list[str]] = []

            def fake_run(args, **_kwargs):
                captured.append(list(args))
                if Path(args[0]).name == "ssh-keygen":
                    destination = Path(args[args.index("-f") + 1])
                    destination.write_text("private", encoding="utf-8")
                    Path(str(destination) + ".pub").write_text(
                        "ssh-ed25519 probe-key test\n", encoding="utf-8"
                    )
                    return subprocess.CompletedProcess(args, 0, "", "")
                return subprocess.CompletedProcess(
                    args,
                    0,
                    "CORESOME_SSH_SESSION_OK\n",
                    "",
                )

            with mock.patch.object(workloads, "run", side_effect=fake_run):
                elapsed = manager._verify_ssh_session(22000, str(runtime))
            self.assertGreaterEqual(elapsed, 0)
            self.assertEqual(authorized.read_bytes(), original)
            ssh_call = next(
                call
                for call in captured
                if Path(call[0]).name == "ssh"
            )
            self.assertIn("-tt", ssh_call)
            self.assertIn("CORESOME_SSH_SESSION_OK", ssh_call[-1])
            (runtime / "sshd-audit-compat.so").unlink()
            with self.assertRaisesRegex(
                WorkloadError, "runtime profile v3 files are incomplete"
            ):
                manager._verify_runtime_ssh_profile(spec)

    def test_runtime_security_drift_is_rejected(self) -> None:
        fixture = CoreFixture()
        try:
            from coresome.state import AgentState
            from coresome.workloads import InstancesManager, WorkloadError

            root = Path(fixture.temporary.name)
            manager = InstancesManager(
                {
                    "tailscale_ip": "100.64.0.2",
                    "instances_dir": str(root / "instances"),
                },
                AgentState(root / "agent-state.json"),
            )
            image_id = "sha256:" + "b" * 64
            spec = {
                "instance_id": "inst-security",
                "allocation_id": "alloc-security",
                "image": "coresome/cuda-ubuntu:phase1",
                "image_id": image_id,
                "security_profile_version": "v2",
                "gpu_uuids": ["GPU-1111"],
                "vcpus": 2,
                "memory_mb": 2048,
                "ssh_public_key": SSH_KEY,
                "env": {},
                "paths": {
                    "runtime_dir": "/tmp/runtime",
                    "workspace_mount": "/tmp/workspace",
                },
            }
            inspect = {
                "Image": image_id,
                "Config": {
                    "Labels": {"coresome.security.profile": "v2"}
                },
                "HostConfig": {
                    "Privileged": False,
                    "ReadonlyRootfs": True,
                    "Runtime": "runc",
                    "IpcMode": "private",
                    "CgroupnsMode": "private",
                    "PidMode": "",
                    "NetworkMode": "coresome-instances",
                    "Memory": 2048 * 1024 * 1024,
                    "MemorySwap": 2048 * 1024 * 1024,
                    "NanoCpus": 2_000_000_000,
                    "PidsLimit": 512,
                    "OomScoreAdj": 500,
                    "Devices": [],
                    "UsernsMode": "",
                    "UTSMode": "",
                    "Tmpfs": {
                        "/tmp": "rw,size=64m,mode=1777",
                        "/run": "rw,size=16m,mode=755",
                        "/root/.cache": "rw,size=512m,mode=700,exec",
                        "/root/.config": "rw,size=64m,mode=700",
                        "/root/.triton": "rw,size=512m,mode=700,exec",
                    },
                    "CapAdd": [
                        "CAP_CHOWN",
                        "CAP_DAC_OVERRIDE",
                        "CAP_FOWNER",
                        "CAP_KILL",
                        "CAP_SETGID",
                        "CAP_SETUID",
                        "CAP_SYS_CHROOT",
                        "CAP_NET_BIND_SERVICE",
                    ],
                    "SecurityOpt": [
                        "no-new-privileges=true",
                        "seccomp=builtin",
                        "apparmor=docker-default",
                    ],
                },
                "Mounts": [
                    {"Destination": "/run/coresome", "RW": False},
                    {"Destination": "/root", "RW": False},
                    {"Destination": "/workspace", "RW": True},
                ],
            }
            manager._inspect_container = lambda _name: inspect  # type: ignore[method-assign]
            manager._verify_container_security("coresome-instance-test", spec)

            inspect["HostConfig"]["Privileged"] = True
            with self.assertRaisesRegex(WorkloadError, "privileged"):
                manager._verify_container_security(
                    "coresome-instance-test", spec
                )
            inspect["HostConfig"]["Privileged"] = False
            inspect["HostConfig"]["CapAdd"].append("CAP_SYS_ADMIN")
            with self.assertRaisesRegex(WorkloadError, "capability"):
                manager._verify_container_security(
                    "coresome-instance-test", spec
                )
            inspect["HostConfig"]["CapAdd"].pop()
            inspect["Image"] = "sha256:" + "c" * 64
            with self.assertRaisesRegex(WorkloadError, "image ID"):
                manager._verify_container_security(
                    "coresome-instance-test", spec
                )
        finally:
            fixture.close()

    def test_signed_image_mode_requires_immutable_registry_digest(self) -> None:
        fixture = CoreFixture()
        try:
            from coresome.state import AgentState
            from coresome.workloads import InstancesManager, WorkloadError

            root = Path(fixture.temporary.name)
            manager = InstancesManager(
                {
                    "tailscale_ip": "100.64.0.2",
                    "instances_dir": str(root / "instances"),
                    "image_signature_required": True,
                },
                AgentState(root / "agent-state.json"),
            )
            with self.assertRaisesRegex(WorkloadError, "immutable digest"):
                manager._verify_signed_image(
                    "coresome/cuda-ubuntu:phase1"
                )
            manager.config["image_signature_required"] = False
            with self.assertRaisesRegex(WorkloadError, "immutable digest"):
                manager._verify_signed_image(
                    "coresome/cuda-ubuntu:phase1",
                    required=True,
                    sbom_required=True,
                )
            with self.assertRaisesRegex(WorkloadError, "dependency"):
                manager._verify_signed_image(
                    "100.106.202.56:9500/coresome/test@sha256:" + "d" * 64,
                    required=True,
                    sbom_required=True,
                )
        finally:
            fixture.close()

    def test_signed_contract_keeps_registry_and_local_ids_distinct(self) -> None:
        from coresome.state import AgentState
        from coresome.template_qualification import (
            evaluate_template_qualification,
        )
        from coresome.workloads import InstancesManager, WorkloadError

        registry_digest = "sha256:" + "b" * 64
        local_image_id = "sha256:" + "c" * 64
        image = "100.106.202.56:9500/coresome/pytorch-cuda@" + registry_digest
        template = {
            "id": "pytorch-cuda",
            "active": True,
            "qualification": "internal-qualified",
            "template_version": "phase2b2",
            "cuda_version": "12.8",
            "image": image,
            "registry_digest": registry_digest,
            "image_digest": None,
            "supply_chain_state": "signed-internal",
        }
        rule = {
            "id": "qual-signed",
            "active": True,
            "host_id": "rig-test",
            "gpu_model": "Test GPU",
            "min_gpu_count": 1,
            "max_gpu_count": 1,
            "driver_min": "580.0.0",
            "driver_max_exclusive": "581.0.0",
            "cuda_version": "12.8",
            "template_version": "phase2b2",
            "registry_digest": registry_digest,
            "image_digest": local_image_id,
            "signature_required": 1,
            "sbom_required": 1,
            "allow_shared_pcie": 1,
            "allow_shared_iommu": 1,
            "min_vcpus": 8,
            "min_memory_mb": 16384,
            "min_storage_bytes": 20 * 1024**3,
            "qualification_state": "internal-qualified",
        }
        decision = evaluate_template_qualification(
            template=template,
            rules=[rule],
            host={"host_id": "rig-test", "status": "ONLINE"},
            eligible_gpus=[
                {
                    "uuid": "GPU-test",
                    "model": "Test GPU",
                    "driver_version": "580.178.04",
                    "topology": {},
                }
            ],
            gpu_model="Test GPU",
            gpu_count=1,
            capacity={"available_rentable_gpu_uuids": ["GPU-test"]},
            vcpus=8,
            memory_mb=16384,
            storage_bytes=20 * 1024**3,
        )
        self.assertTrue(decision.qualified)
        contract = decision.contract(template)
        self.assertEqual(contract["registry_digest"], registry_digest)
        self.assertEqual(contract["image_digest"], local_image_id)
        self.assertTrue(contract["signature_required"])
        self.assertTrue(contract["sbom_required"])

        wrong_registry = {**rule, "registry_digest": "sha256:" + "d" * 64}
        self.assertFalse(
            evaluate_template_qualification(
                template=template,
                rules=[wrong_registry],
                host={"host_id": "rig-test", "status": "ONLINE"},
                eligible_gpus=[
                    {
                        "uuid": "GPU-test",
                        "model": "Test GPU",
                        "driver_version": "580.178.04",
                        "topology": {},
                    }
                ],
                gpu_model="Test GPU",
                gpu_count=1,
                capacity={"available_rentable_gpu_uuids": ["GPU-test"]},
                vcpus=8,
                memory_mb=16384,
                storage_bytes=20 * 1024**3,
            ).qualified
        )

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            manager = InstancesManager(
                {"instances_dir": str(root / "instances")},
                AgentState(root / "agent-state.json"),
            )
            with self.assertRaisesRegex(
                WorkloadError, "invalid registry or local image digest"
            ):
                manager._validate_template_qualification(
                    {
                        **contract,
                        "gpu_count": 0,
                        "registry_digest": "sha256:" + "d" * 64,
                    },
                    [],
                    local_image_id,
                    image,
                )

    def test_signed_image_verification_uses_configurable_long_timeout(self) -> None:
        from coresome.state import AgentState
        from coresome.workloads import InstancesManager

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            tools = root / "security"
            tools.mkdir()
            cosign = tools / "cosign"
            public_key = tools / "image-signing.pub"
            registry_ca = tools / "registry-ca.crt"
            registry_config = root / "registry" / "config.json"
            registry_config.parent.mkdir()
            for path in (cosign, public_key, registry_ca, registry_config):
                path.write_text("test", encoding="utf-8")
            manager = InstancesManager(
                {
                    "instances_dir": str(root / "instances"),
                    "cosign_bin": str(cosign),
                    "image_verification_key": str(public_key),
                    "registry_ca_file": str(registry_ca),
                    "registry_docker_config": str(registry_config),
                    "image_verification_timeout_s": 420,
                },
                AgentState(root / "agent-state.json"),
            )
            calls = []

            def fake_run(args, **kwargs):
                calls.append((args, kwargs))
                return subprocess.CompletedProcess(
                    args, 0, stdout="", stderr=""
                )

            image = (
                "100.106.202.56:9500/phase2b2/pytorch-cuda@"
                + "sha256:" + "a" * 64
            )
            with mock.patch("coresome.workloads.run", side_effect=fake_run):
                result = manager._verify_signed_image(
                    image,
                    required=True,
                    sbom_required=True,
                )
            self.assertTrue(result["signature_verified"])
            self.assertTrue(result["sbom_verified"])
            self.assertEqual([item[1]["timeout"] for item in calls], [420, 420])
            self.assertEqual(
                {item[1]["env"]["DOCKER_CONFIG"] for item in calls},
                {str(registry_config.parent)},
            )
            self.assertEqual(
                {item[1]["env"]["SSL_CERT_FILE"] for item in calls},
                {str(registry_ca)},
            )

    def test_qualification_topology_fails_closed_and_agent_rechecks_numa(self) -> None:
        from coresome.state import AgentState
        from coresome.template_qualification import (
            evaluate_template_qualification,
        )
        from coresome.workloads import InstancesManager, WorkloadError

        template = {
            "id": "pytorch-cuda",
            "active": True,
            "qualification": "internal-qualified",
            "template_version": "phase2b2",
            "cuda_version": "12.8",
            "image": "coresome/pytorch-cuda:phase2b2",
            "image_digest": None,
        }
        rule = {
            "id": "qual-numa",
            "active": True,
            "host_id": "rig-test",
            "gpu_model": "Test GPU",
            "min_gpu_count": 2,
            "max_gpu_count": 2,
            "driver_min": "580.0.0",
            "driver_max_exclusive": "581.0.0",
            "cuda_version": "12.8",
            "template_version": "phase2b2",
            "image_digest": None,
            "signature_required": 0,
            "sbom_required": 0,
            "allow_shared_pcie": 1,
            "allow_shared_iommu": 1,
            "require_same_numa": 1,
            "min_vcpus": 16,
            "min_memory_mb": 32768,
            "min_storage_bytes": 40 * 1024**3,
            "qualification_state": "internal-qualified",
        }
        gpus = [
            {
                "uuid": "GPU-numa-0",
                "model": "Test GPU",
                "driver_version": "580.178.04",
                "topology": {"numa_node": 0},
            },
            {
                "uuid": "GPU-numa-1",
                "model": "Test GPU",
                "driver_version": "580.178.04",
                "topology": {"numa_node": 1},
            },
        ]
        kwargs = {
            "template": template,
            "rules": [rule],
            "host": {"host_id": "rig-test", "status": "ONLINE"},
            "eligible_gpus": gpus,
            "gpu_model": "Test GPU",
            "gpu_count": 2,
            "capacity": {
                "available_rentable_gpu_uuids": [
                    "GPU-numa-0",
                    "GPU-numa-1",
                ]
            },
            "vcpus": 16,
            "memory_mb": 32768,
            "storage_bytes": 40 * 1024**3,
        }
        rejected = evaluate_template_qualification(**kwargs)
        self.assertFalse(rejected.qualified)
        self.assertEqual(rejected.code, "GPU_TOPOLOGY_UNQUALIFIED")
        self.assertIn("one NUMA node", rejected.reason)

        same_numa_gpus = [
            {**gpus[0]},
            {**gpus[1], "topology": {"numa_node": 0}},
        ]
        accepted = evaluate_template_qualification(
            **{**kwargs, "eligible_gpus": same_numa_gpus}
        )
        self.assertTrue(accepted.qualified)
        self.assertEqual(accepted.details["selected_numa_node"], 0)

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            manager = InstancesManager(
                {"instances_dir": str(root / "instances")},
                AgentState(root / "agent-state.json"),
            )
            contract = {
                "qualification_id": "qual-numa",
                "gpu_model": "Test GPU",
                "gpu_count": 2,
                "driver_min": "580.0.0",
                "driver_max_exclusive": "581.0.0",
                "require_same_numa": True,
            }

            def fake_cmd(args, **kwargs):
                gpu_uuid = args[args.index("-i") + 1]
                suffix = "0" if gpu_uuid.endswith("0") else "1"
                return subprocess.CompletedProcess(
                    args,
                    0,
                    stdout=f"Test GPU, 580.178.04, 0000:0{suffix}:00.0\n",
                    stderr="",
                )

            manager._cmd = fake_cmd
            with mock.patch(
                "coresome.workloads.pcie_topology",
                side_effect=[
                    {"numa_node": 0},
                    {"numa_node": 1},
                ],
            ):
                with self.assertRaisesRegex(WorkloadError, "one NUMA node"):
                    manager._validate_template_qualification(
                        contract,
                        ["GPU-numa-0", "GPU-numa-1"],
                        "sha256:" + "a" * 64,
                    )
            with mock.patch(
                "coresome.workloads.pcie_topology",
                side_effect=[
                    {"numa_node": 0},
                    {"numa_node": 0},
                ],
            ):
                manager._validate_template_qualification(
                    contract,
                    ["GPU-numa-0", "GPU-numa-1"],
                    "sha256:" + "a" * 64,
                )

    def test_ssh_environment_preserves_literal_percent_values(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            from coresome.state import AgentState
            from coresome.workloads import InstancesManager

            root = Path(temporary)
            runtime = root / "runtime"
            runtime.mkdir()
            workspace = root / "workspace"
            workspace.mkdir()
            config = {
                "tailscale_ip": "100.64.0.2",
                "instances_dir": str(root / "instances"),
            }
            manager = InstancesManager(config, AgentState(root / "agent-state.json"))
            manager._prepare_runtime(
                {
                    "runtime_dir": str(runtime),
                    "workspace_mount": str(workspace),
                },
                SSH_KEY,
                {"MY_TEST": "hello-world", "PCT": "100%%", "SINGLE": "%s"},
                "inst-aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee",
            )
            environment = (
                runtime / "root-home" / ".ssh" / "environment"
            ).read_text(encoding="utf-8")
            self.assertIn("MY_TEST=hello-world\n", environment)
            self.assertIn("PCT=100%%\n", environment)
            self.assertIn("SINGLE=%s\n", environment)
            self.assertIn(
                "CORESOME_INSTANCE_ID=inst-aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee\n",
                environment,
            )
            self.assertIn("USE_HUB_KERNELS=NO\n", environment)
            from coresome.common import validate_env

            with self.assertRaisesRegex(ValueError, "reserved"):
                validate_env({"USE_HUB_KERNELS": "YES"})

    def test_agent_reconciles_local_customer_workloads_during_control_outage(
        self,
    ) -> None:
        from coresome.agent import Agent

        class Workloads:
            def __init__(self) -> None:
                self.calls = 0
                self.mining_enforcement_calls = 0

            def ensure_miners_disabled_for_claims(self) -> None:
                self.mining_enforcement_calls += 1

            def prune_expired_access_keys(self) -> int:
                return 0

            def reconcile_running_containers(self) -> dict:
                self.calls += 1
                agent.stop_event.set()
                return {"restarted": [], "errors": []}

        agent = object.__new__(Agent)
        agent.stop_event = __import__("threading").Event()
        agent.config_lock = __import__("threading").Lock()
        agent.config = {}
        agent.heartbeat_interval = 0.001
        agent.workloads = Workloads()

        def fail_heartbeat() -> None:
            raise RuntimeError("control plane unavailable")

        agent.heartbeat_once = fail_heartbeat  # type: ignore[method-assign]
        agent.workloads.reconcile_local = lambda: {}
        agent.command_loop = lambda: self.assertTrue(agent.stop_event.wait(3))
        agent.run()
        self.assertEqual(agent.workloads.calls, 1)
        self.assertEqual(agent.workloads.mining_enforcement_calls, 1)


class StorageAccountingTests(unittest.TestCase):
    def test_cryptsetup_key_file_size_is_explicit(self) -> None:
        source = (ROOT / "coresome" / "storage.py").read_text(
            encoding="utf-8"
        )
        self.assertGreaterEqual(source.count('"--keyfile-size"'), 2)
        self.assertIn('"--pbkdf",\n                    "pbkdf2"', source)
        self.assertIn("STORAGE_KEY_BYTES = 64", source)
        self.assertIn("secrets.token_hex(STORAGE_KEY_BYTES // 2)", source)

    def test_storage_inventory_distinguishes_materialized_reservations(self) -> None:
        from coresome.state import AgentState
        from coresome.workloads import InstancesManager

        gib = 1024**3
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            state = AgentState(root / "agent-state.json")
            manager = InstancesManager(
                {
                    "instances_dir": str(root / "instances"),
                    "storage_infrastructure_reserve_gb": 50,
                },
                state,
            )

            class FakeStorage:
                def __init__(self, materialized: int) -> None:
                    self.materialized = materialized

                def usage_bytes(self, _attachment: dict) -> int:
                    return 10 * gib

                def materialized_bytes(self, _attachment: dict) -> int:
                    return self.materialized

            state.put_allocation(
                "alloc-storage",
                {
                    "allocation_id": "alloc-storage",
                    "instance_id": "inst-aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee",
                    "gpu_uuids": ["GPU-1111"],
                    "desired_state": "PROVISIONING",
                    "storage_bytes": 100 * gib,
                    "provision_spec": {"storage_bytes": 100 * gib},
                    "storage": {"capacity_bytes": 100 * gib},
                },
            )
            manager.docker_storage_usage = lambda: {  # type: ignore[method-assign]
                "images_bytes": 0,
                "containers_bytes": 0,
                "volumes_bytes": 0,
                "build_cache_bytes": 0,
                "docker_filesystem_used_bytes": 1100 * gib,
                "docker_backing_physical_bytes": 200 * gib,
            }

            manager.storage = FakeStorage(100 * gib)  # type: ignore[assignment]
            materialized = manager.storage_inventory(
                2000 * gib, 900 * gib
            )
            self.assertEqual(
                materialized["customer_reserved_bytes"], 100 * gib
            )
            self.assertEqual(
                materialized["customer_materialized_bytes"], 100 * gib
            )
            self.assertEqual(
                materialized["unmaterialized_reserved_bytes"], 0
            )
            self.assertEqual(
                materialized["remaining_uncommitted_bytes"], 850 * gib
            )
            self.assertEqual(
                materialized["infrastructure_used_bytes"], 800 * gib
            )

            manager.storage = FakeStorage(0)  # type: ignore[assignment]
            pending = manager.storage_inventory(2000 * gib, 900 * gib)
            self.assertEqual(
                pending["unmaterialized_reserved_bytes"], 100 * gib
            )
            self.assertEqual(
                pending["remaining_uncommitted_bytes"], 750 * gib
            )
            self.assertEqual(
                pending["infrastructure_used_bytes"], 900 * gib
            )


class HostAuthenticationSecurityTests(unittest.TestCase):
    def setUp(self) -> None:
        self.fixture = CoreFixture()
        self.fixture.add_host("secure-rig", "aa", 1)
        connection = self.fixture.database.connect()
        try:
            row = connection.execute(
                "SELECT cert_fingerprint FROM hosts WHERE host_id = 'secure-rig'"
            ).fetchone()
            self.old_fingerprint = row["cert_fingerprint"]
        finally:
            connection.close()

    def tearDown(self) -> None:
        self.fixture.close()

    def test_nonce_is_single_use_and_timestamp_is_bounded(self) -> None:
        now = int(time.time())
        nonce = "a" * 32
        self.fixture.core.accept_request_nonce("secure-rig", nonce, now)
        with self.assertRaisesRegex(CoreError, "replayed"):
            self.fixture.core.accept_request_nonce("secure-rig", nonce, now)
        with self.assertRaisesRegex(CoreError, "window"):
            self.fixture.core.accept_request_nonce("secure-rig", "b" * 32, now - 3600)
        with self.assertRaisesRegex(CoreError, "nonce"):
            self.fixture.core.accept_request_nonce("secure-rig", "invalid", now)

    def test_certificate_rotation_has_overlap_then_revocation_is_final(self) -> None:
        new_fingerprint = "f" * 64
        self.fixture.core.rotate_host_certificate(
            "secure-rig", self.old_fingerprint, new_fingerprint
        )
        self.assertEqual(
            self.fixture.core.authenticate_host(self.old_fingerprint),
            "secure-rig",
        )
        self.assertEqual(
            self.fixture.core.authenticate_host(new_fingerprint),
            "secure-rig",
        )
        self.fixture.core.revoke_host_certificate("secure-rig")
        self.assertIsNone(self.fixture.core.authenticate_host(new_fingerprint))
        self.assertIsNone(self.fixture.core.authenticate_host(self.old_fingerprint))
        connection = self.fixture.database.connect()
        try:
            row = connection.execute(
                "SELECT status FROM hosts WHERE host_id = 'secure-rig'"
            ).fetchone()
            self.assertEqual(row["status"], "MAINTENANCE")
        finally:
            connection.close()


class NetworkPolicyTests(unittest.TestCase):
    def test_egress_policy_denies_management_and_restricts_new_ports(self) -> None:
        from coresome.network_policy import desired_host_input_rules, desired_rules

        rules = desired_rules("coresome-inst0", ("31.97.46.227/32",))
        flattened = [" ".join(rule) for rule in rules]
        self.assertTrue(any("100.64.0.0/10" in rule and "DROP" in rule for rule in flattened))
        self.assertTrue(any("172.16.0.0/12" in rule and "DROP" in rule for rule in flattened))
        self.assertTrue(any("169.254.0.0/16" in rule and "DROP" in rule for rule in flattened))
        self.assertTrue(any("31.97.46.227/32" in rule and "DROP" in rule for rule in flattened))
        self.assertTrue(
            any(
                "-p tcp" in rule
                and "--dports 80,443" in rule
                and "REJECT" in rule
                for rule in flattened
            )
        )
        self.assertFalse(any("--dports 53," in rule for rule in flattened))
        self.assertEqual(flattened[0].split()[-2:], ["-j", "RETURN"])
        self.assertIn("ESTABLISHED,RELATED", flattened[0])
        self.assertEqual(
            desired_host_input_rules("coresome-inst0"),
            [
                [
                    "-i",
                    "coresome-inst0",
                    "-m",
                    "conntrack",
                    "--ctstate",
                    "ESTABLISHED,RELATED",
                    "-j",
                    "RETURN",
                ],
                ["-i", "coresome-inst0", "-j", "DROP"],
            ],
        )

    def test_instance_rate_limit_is_scoped_and_configurable(self) -> None:
        from types import SimpleNamespace

        from coresome.network_policy import ensure_instance_rate_limit

        commands: list[list[str]] = []

        def callback(args: list[str]):
            commands.append(args)
            if args[1].startswith("list table"):
                return SimpleNamespace(returncode=1, stdout="", stderr="")
            return SimpleNamespace(returncode=0, stdout="", stderr="")

        result = ensure_instance_rate_limit(
            "/usr/sbin/nft",
            "alloc-rate-test",
            "172.18.0.9",
            250,
            1000,
            "coresome-inst0",
            callback=callback,
        )
        self.assertTrue(result["changed"])
        joined = "\n".join(" ".join(command) for command in commands)
        self.assertIn("ip saddr 172.18.0.9", joined)
        self.assertIn("limit rate over 32 mbytes/second", joined)
        self.assertIn("ip daddr 172.18.0.9", joined)
        self.assertIn("limit rate over 125 mbytes/second", joined)
        self.assertIn('iifname != "coresome-inst0"', joined)

    def test_abuse_signals_use_measured_rates(self) -> None:
        fixture = CoreFixture()
        try:
            now = 1000.0
            signals = fixture.core._instance_abuse_signals(
                {"memory_mb": 2048},
                {
                    "cpu_percent": 99.0,
                    "memory_mb": 2000.0,
                    "network_tx_bytes": 500_000_000,
                    "network_rx_bytes": 3_000_000_000,
                    "block_write_bytes": 1_000_000_000,
                },
                {
                    "collected_at": now - 10,
                    "detail_json": json.dumps(
                        {
                            "network_tx_bytes": 0,
                            "network_rx_bytes": 0,
                            "block_write_bytes": 0,
                        }
                    ),
                },
                now,
            )
            kinds = {signal["kind"] for signal in signals}
            self.assertEqual(
                kinds,
                {"cpu", "memory", "upload", "download", "block_write"},
            )
        finally:
            fixture.close()


class InventoryTests(unittest.TestCase):
    def test_gpu_utilization_rejects_internally_inconsistent_idle_reading(self) -> None:
        from coresome.inventory import _utilization_quality

        effective, quality, reason = _utilization_quality(
            reported=100.0,
            vram_used_mb=2,
            power_draw_w=58.0,
            power_limit_w=320.0,
            performance_state="P8",
            compute_processes=0,
        )
        self.assertIsNone(effective)
        self.assertEqual(quality, "unreliable")
        self.assertIn("indicated an idle GPU", reason)

        effective, quality, reason = _utilization_quality(
            reported=100.0,
            vram_used_mb=7000,
            power_draw_w=310.0,
            power_limit_w=320.0,
            performance_state="P0",
            compute_processes=2,
        )
        self.assertEqual(effective, 100.0)
        self.assertEqual(quality, "measured")
        self.assertEqual(reason, "")

        effective, quality, reason = _utilization_quality(
            reported=100.0,
            vram_used_mb=2,
            power_draw_w=63.0,
            power_limit_w=320.0,
            performance_state="P0",
            compute_processes=0,
        )
        self.assertIsNone(effective)
        self.assertEqual(quality, "unreliable")
        self.assertIn("indicated an idle GPU", reason)

    def test_host_inventory_reports_actual_pressure_metrics(self) -> None:
        from types import SimpleNamespace
        from unittest import mock

        from coresome import inventory

        stat = SimpleNamespace(
            f_blocks=250,
            f_bavail=225,
            f_frsize=1024**3,
        )
        with (
            mock.patch.object(
                inventory, "collect_gpu_inventory", return_value=[]
            ),
            mock.patch.object(
                inventory, "_disk_stats", return_value=(2000.0, 1800.0)
            ),
            mock.patch.object(inventory.os, "statvfs", return_value=stat),
            mock.patch.object(inventory, "_memory_total_mb", return_value=128000),
            mock.patch.object(
                inventory, "_memory_available_mb", return_value=113000
            ),
            mock.patch.object(inventory, "_load_1m", return_value=7.5),
        ):
            payload = inventory.collect_host_inventory({})
        self.assertEqual(payload["memory_total_mb"], 128000)
        self.assertEqual(payload["memory_available_mb"], 113000)
        self.assertEqual(payload["cpu_load_1m"], 7.5)
        self.assertEqual(payload["disk_total_bytes"], 250 * 1024**3)


class WorkspaceAccessControlTests(unittest.TestCase):
    def setUp(self) -> None:
        self.fixture = CoreFixture()
        self.fixture.config["workspace_access_source_ips"] = [
            "100.119.169.43"
        ]
        self.fixture.core.config["workspace_access_source_ips"] = [
            "100.119.169.43"
        ]
        self.fixture.add_host("rig-a", "access", 2)

    def tearDown(self) -> None:
        self.fixture.close()

    def _ready_instance(self) -> str:
        instance = self.fixture.core.scheduler.create_instance(
            {
                "name": "workspace-access",
                "image": "coresome/cuda-ubuntu:phase1",
                "gpu_count": 1,
                "vcpus": 4,
                "memory_mb": 8192,
                "disk_gb": 40,
                "ssh_public_key": SSH_KEY,
            }
        )
        prepared = self.fixture.core.claim_command("rig-a")
        assert prepared is not None and prepared["kind"] == "prepare_gpus"
        self.fixture.core.command_result(
            "rig-a",
            prepared["id"],
            success=True,
            result={"prepared_at": utc_now(), "latencies_s": {}},
            error=None,
        )
        provision = self.fixture.core.claim_command("rig-a")
        assert provision is not None and provision["kind"] == "provision_instance"
        self.fixture.core.command_result(
            "rig-a",
            provision["id"],
            success=True,
            result={
                "ready_at": time.time(),
                "ssh_host": "100.64.0.1",
                "ssh_port": 22000,
                "ssh_host_key_fingerprint": "SHA256:test",
                "container_name": "coresome-instance-test",
                "latencies_s": {},
            },
            error=None,
        )
        return instance["id"]

    def test_access_session_installs_scoped_key_and_is_revoked_with_stop(self) -> None:
        instance_id = self._ready_instance()
        created = self.fixture.core.request_workspace_access(
            instance_id,
            tool="terminal",
            public_key=SSH_KEY,
            ttl_s=300,
        )
        self.assertEqual(created["state"], "REQUESTED")
        command = self.fixture.core.claim_command("rig-a")
        self.assertIsNotNone(command)
        assert command is not None
        self.assertEqual(command["kind"], "install_access_key")
        self.assertEqual(
            command["payload"]["source_ips"],
            ["100.119.169.43", "100.64.0.1"],
        )
        self.fixture.core.command_result(
            "rig-a",
            command["id"],
            success=True,
            result={
                "access_id": created["id"],
                "ssh_host": "100.64.0.1",
                "ssh_port": 22000,
                "host_public_key": SSH_KEY,
                "host_key_fingerprint": "SHA256:test",
                "expires_at": created["expires_at"],
            },
            error=None,
        )
        active = self.fixture.core.workspace_access_status(created["id"])
        self.assertEqual(active["state"], "ACTIVE")
        self.assertEqual(active["endpoint"]["ssh_port"], 22000)
        self.fixture.core.request_stop(instance_id)
        revoked = self.fixture.core.workspace_access_status(created["id"])
        self.assertEqual(revoked["state"], "REVOKED")
        self.assertIsNone(revoked["endpoint"])

    def test_access_rejects_non_ready_instance_and_invalid_key(self) -> None:
        with self.assertRaises(CoreError):
            self.fixture.core.request_workspace_access(
                "missing", tool="files", public_key=SSH_KEY
            )
        instance_id = self._ready_instance()
        with self.assertRaises(CoreError):
            self.fixture.core.request_workspace_access(
                instance_id,
                tool="files",
                public_key="ssh-rsa AAAAB3NzaC1yc2EAAAADAQABAAABAQ test",
            )

    def test_application_access_is_accepted_by_broker_constraint(self) -> None:
        instance_id = self._ready_instance()
        created = self.fixture.core.request_workspace_access(
            instance_id,
            tool="application",
            public_key=SSH_KEY,
            ttl_s=300,
        )
        self.assertEqual(created["state"], "REQUESTED")
        command = self.fixture.core.claim_command("rig-a")
        self.assertIsNotNone(command)
        assert command is not None
        self.assertEqual(command["kind"], "install_access_key")
        self.assertEqual(command["payload"]["tool"], "application")

    def test_public_ssh_access_is_accepted_with_the_long_lease_window(self) -> None:
        instance_id = self._ready_instance()
        created = self.fixture.core.request_workspace_access(
            instance_id,
            tool="ssh",
            public_key=SSH_KEY,
            ttl_s=28_800,
        )
        self.assertEqual(created["state"], "REQUESTED")
        command = self.fixture.core.claim_command("rig-a")
        self.assertIsNotNone(command)
        assert command is not None
        self.assertEqual(command["kind"], "install_access_key")
        self.assertEqual(command["payload"]["tool"], "ssh")
        self.assertGreater(
            float(command["payload"]["expires_at"]) - time.time(),
            25_000,
        )


class WorkspaceRuntimeKeyTests(unittest.TestCase):
    def test_agent_installs_source_and_tool_scoped_ephemeral_keys(self) -> None:
        from coresome.state import AgentState
        from coresome.workloads import InstancesManager

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            runtime = root / "runtime"
            manager = InstancesManager(
                {
                    "tailscale_ip": "100.64.0.2",
                    "instances_dir": str(root / "instances"),
                },
                AgentState(root / "agent-state.json"),
            )
            manager._prepare_runtime(
                {"runtime_dir": str(runtime)},
                SSH_KEY,
                {},
                "inst-key-test",
                access_path_id="a" * 32,
            )
            manager.state.put_allocation(
                "alloc-key-test",
                {
                    "allocation_id": "alloc-key-test",
                    "instance_id": "inst-key-test",
                    "desired_state": "RUNNING",
                    "container_name": "coresome-instance-key-test",
                    "ssh_port": 22000,
                    "paths": {"runtime_dir": str(runtime)},
                },
            )
            expires_at = time.time() + 300
            with mock.patch.object(
                manager,
                "_inspect_container",
                return_value={"State": {"Running": True}},
            ), mock.patch.object(
                manager,
                "_docker",
                return_value=subprocess.CompletedProcess(
                    [], 0, '[{"Gateway":"172.18.0.1"}]', ""
                ),
            ):
                endpoint = manager.install_access_key(
                    {
                        "instance_id": "inst-key-test",
                        "access_id": "access-" + "00000000-0000-0000-0000-000000000001",
                        "tool": "files",
                        "public_key": SSH_KEY,
                        "expires_at": expires_at,
                        "source_ips": ["100.119.169.43"],
                    }
                )
            authorized = (runtime / "authorized_keys").read_text(
                encoding="utf-8"
            )
            line = next(
                item
                for item in authorized.splitlines()
                if "coresome-access:" in item
            )
            self.assertIn(
                'from="100.119.169.43,172.18.0.1"', line
            )
            self.assertIn('expiry-time="', line)
            self.assertIn("no-pty", line)
            self.assertIn(
                'command="/usr/bin/python3 -I /run/coresome/workspace_bridge.py serve"',
                line,
            )
            self.assertNotIn("restrict", line)
            self.assertEqual(endpoint["ssh_port"], 22000)
            manager.revoke_access_key(
                {
                    "instance_id": "inst-key-test",
                    "access_id": "access-" + "00000000-0000-0000-0000-000000000001",
                }
            )
            remaining = (runtime / "authorized_keys").read_text(
                encoding="utf-8"
            )
            self.assertNotIn("coresome-access:", remaining)
            self.assertIn(SSH_KEY, remaining)


if __name__ == "__main__":
    unittest.main()

