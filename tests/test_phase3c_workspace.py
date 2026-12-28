from __future__ import annotations

import hashlib
import json
import os
import copy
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
from commercial.service import CommercialService, ServiceError
from coresome.agent import Agent
from coresome.model_cache import HostModelCache, ModelCacheError, validate_manifest
from tests.test_commercial_platform import (
    MODEL,
    CommercialFixture,
    FakeGateway,
)
from tests.test_phase1_core import CoreFixture, SSH_KEY
from coresome.common import utc_now
from coresome.core import CoreError
from coresome.scheduler import NoCapacityError
from coresome.workloads import (
    STORAGE_ONLY_CAPABILITIES,
    InstancesManager,
    WorkloadError,
)


def _capture_exception(callback, failures: list[BaseException]) -> None:
    try:
        callback()
    except BaseException as error:  # pragma: no cover - surfaced by assertion
        failures.append(error)


class StorageOnlyLifecycleTests(unittest.TestCase):
    def test_storage_only_openssh_capability_allowlist_is_minimal(self) -> None:
        self.assertEqual(
            set(STORAGE_ONLY_CAPABILITIES),
            {
                "CHOWN",
                "DAC_OVERRIDE",
                "SETGID",
                "SETUID",
                "SYS_CHROOT",
            },
        )

    def test_stopped_storage_accepts_only_next_generation_resume_fence(self) -> None:
        manager = object.__new__(InstancesManager)
        record = {
            "desired_state": "STOPPED_STORAGE",
            "fence_token": "old-fence",
            "compute_generation": 1,
        }
        manager._accept_prepare_fence(
            record,
            fence_token="new-fence",
            compute_generation=2,
            resume=True,
        )
        with self.assertRaisesRegex(WorkloadError, "stale fence"):
            manager._accept_prepare_fence(
                record,
                fence_token="new-fence",
                compute_generation=3,
                resume=True,
            )
        with self.assertRaisesRegex(WorkloadError, "stale fence"):
            manager._accept_prepare_fence(
                record,
                fence_token="new-fence",
                compute_generation=2,
                resume=False,
            )
        manager._accept_release_fence(
            record,
            fence_token="new-fence",
            compute_generation=2,
            release_compute=True,
        )
        with self.assertRaisesRegex(WorkloadError, "stale or unknown"):
            manager._accept_release_fence(
                record,
                fence_token="new-fence",
                compute_generation=3,
                release_compute=True,
            )

    def test_stopped_storage_releases_and_does_not_block_ssh_ports(self) -> None:
        class State:
            @staticmethod
            def snapshot():
                return {
                    "allocations": {
                        "old-storage": {
                            "desired_state": "STOPPED_STORAGE",
                            "ssh_port": 22000,
                        },
                        "active-compute": {
                            "desired_state": "RUNNING",
                            "ssh_port": 22001,
                        },
                    }
                }

        manager = object.__new__(InstancesManager)
        manager.state = State()
        manager.tailscale_ip = "127.0.0.1"
        manager.port_min = 22000
        manager.port_max = 22010
        with mock.patch("coresome.workloads.socket.socket") as socket_factory:
            probe = socket_factory.return_value.__enter__.return_value
            probe.bind.return_value = None
            # The stopped storage record must not pin port 22000 after its
            # compute container and port claim have been released.
            self.assertEqual(manager._choose_port(), 22000)
            manager._validate_port(22000, "new-allocation")
            with self.assertRaisesRegex(WorkloadError, "active-compute"):
                manager._validate_port(22001, "new-allocation")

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

    def test_automatic_restart_skips_a_more_attractive_unqualified_family(self):
        instance = self.create_ready()
        original = instance["gpus"][0]["model"]
        self.stop(instance["id"])
        connection = self.fixture.database.connect()
        try:
            # One available 4080 ranks before the original, alphabetically
            # later GPU on a mixed host. It cannot satisfy this rental.
            connection.execute(
                "UPDATE gpus SET model=? WHERE gpu_uuid NOT IN "
                "(SELECT gpu_uuid FROM instance_gpus WHERE instance_id=?)",
                ("NVIDIA GeForce RTX 4080", instance["id"]),
            )
            connection.commit()
        finally:
            connection.close()
        self.assertGreater(original, "NVIDIA GeForce RTX 4080")
        resumed = self.fixture.core.scheduler.reserve_restart(instance["id"])
        self.assertEqual(resumed["status"], "STARTING")
        self.assertEqual([gpu["model"] for gpu in resumed["gpus"]], [original])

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

    def test_confirmed_release_ignores_stale_heartbeat_claim(self) -> None:
        instance = self.create_ready("stale-claim")
        connection = self.fixture.database.connect()
        try:
            allocation = connection.execute(
                "SELECT id FROM allocations WHERE instance_id = ?",
                (instance["id"],),
            ).fetchone()
            gpu = connection.execute(
                "SELECT gpu_uuid FROM instance_gpus WHERE instance_id = ?",
                (instance["id"],),
            ).fetchone()
            assert allocation is not None and gpu is not None
            now = time.time()
            connection.execute(
                """
                INSERT INTO agent_local_claims(
                    host_id, allocation_id, gpu_uuid, instance_id,
                    desired_state, ssh_port, first_seen_at, observed_at
                ) VALUES ('rig-a', ?, ?, ?, 'RUNNING', 22000, ?, ?)
                """,
                (
                    allocation["id"],
                    gpu["gpu_uuid"],
                    instance["id"],
                    now,
                    now,
                ),
            )
            connection.commit()
        finally:
            connection.close()

        self.stop(instance["id"])
        connection = self.fixture.database.connect()
        try:
            self.assertEqual(
                connection.execute(
                    "SELECT COUNT(*) FROM agent_local_claims WHERE allocation_id = ?",
                    (allocation["id"],),
                ).fetchone()[0],
                0,
            )
            with self.fixture.database.transaction(connection):
                self.fixture.core._sync_agent_local_claims(
                    connection,
                    "rig-a",
                    [
                        {
                            "allocation_id": allocation["id"],
                            "instance_id": instance["id"],
                            "gpu_uuids": [gpu["gpu_uuid"]],
                            "desired_state": "RUNNING",
                            "ssh_port": 22000,
                        }
                    ],
                    {gpu["gpu_uuid"]},
                    time.time(),
                )
            self.assertEqual(
                connection.execute(
                    "SELECT COUNT(*) FROM agent_local_claims WHERE allocation_id = ?",
                    (allocation["id"],),
                ).fetchone()[0],
                0,
            )
        finally:
            connection.close()

    def test_termination_excludes_its_stopped_storage_service_from_unaffected_check(self) -> None:
        manager = object.__new__(InstancesManager)
        record = {
            "instance_id": "inst-9cae423a-6a90-4002-b4c4-42b113d973bf",
            "container_name": "coresome-instance-9cae423a-6a90-40",
        }
        owned = manager._owned_container_names(record)
        self.assertEqual(
            owned,
            {
                "coresome-instance-9cae423a-6a90-40",
                "coresome-storage-9cae423a-6a90-40",
            },
        )
        running = {
            "compute-id": "coresome-instance-9cae423a-6a90-40",
            "storage-id": "coresome-storage-9cae423a-6a90-40",
            "other-id": "unrelated-production-container",
        }
        with mock.patch.object(
            manager, "_running_containers", return_value=running
        ), mock.patch.object(manager, "_power_limits", return_value={}):
            before, _ = manager._unaffected_snapshot(
                [], exclude_names=owned
            )
        self.assertEqual(
            before, {"other-id": "unrelated-production-container"}
        )

    def test_running_termination_restores_mining_but_stopped_termination_does_not_claim_gpus(self) -> None:
        running = self.create_ready("running-termination")
        self.fixture.core.request_terminate(running["id"])
        terminate_running = self.fixture.core.claim_command("rig-a")
        self.assertEqual(terminate_running["kind"], "terminate_instance")
        self.assertTrue(terminate_running["payload"]["restart_mining"])
        self.assertFalse(terminate_running["payload"]["skip_mining_recovery"])
        self.assertTrue(
            any(terminate_running["payload"]["restart_mining_by_gpu"].values())
        )
        self.fixture.core.command_result(
            "rig-a",
            terminate_running["id"],
            success=True,
            result={
                "terminated_at": time.time(),
                "mining_recovered": True,
                "mining_started_by_gpu": {
                    key: True
                    for key in terminate_running["payload"][
                        "restart_mining_by_gpu"
                    ]
                },
                "latencies_s": {},
            },
            error=None,
        )

        stopped = self.create_ready("stopped-termination")
        self.stop(stopped["id"])
        self.fixture.core.request_terminate(stopped["id"])
        terminate_stopped = self.fixture.core.claim_command("rig-a")
        self.assertEqual(terminate_stopped["kind"], "terminate_instance")
        self.assertFalse(terminate_stopped["payload"]["restart_mining"])
        self.assertTrue(terminate_stopped["payload"]["skip_mining_recovery"])
        self.assertEqual(
            terminate_stopped["payload"]["restart_mining_by_gpu"], {}
        )

    def test_heartbeat_repairs_stale_mining_intent_only_from_running_miner(self) -> None:
        instance = self.create_ready("heartbeat-mining")
        gpu_uuid = next(
            gpu["uuid"]
            for gpu in self.fixture.core.overview()["gpus"]
            if gpu["instance_id"] == instance["id"]
        )
        self.stop(instance["id"])
        connection = self.fixture.database.connect()
        try:
            connection.execute(
                "UPDATE gpus SET desired_mining = 0 WHERE gpu_uuid = ?",
                (gpu_uuid,),
            )
        finally:
            connection.close()
        current = next(
            gpu
            for gpu in self.fixture.core.overview()["gpus"]
            if gpu["uuid"] == gpu_uuid
        )
        gpu_payload = {
            "uuid": gpu_uuid,
            "alias": current.get("alias") or "01",
            "pci_bus_id": current.get("pci_bus_id") or "0000:01:00.0",
            "model": current["model"],
            "vram_mb": current["vram_mb"],
            "driver_version": "580.0",
            "health": {"status": "ok", "detail": ""},
            "mining_enabled": True,
            "mining_active": True,
        }
        self.fixture.core.heartbeat(
            "rig-a",
            {
                "hostname": "rig-a",
                "agent_version": "test",
                "cpu_threads": 48,
                "memory_total_mb": 128000,
                "disk_total_gb": 2000,
                "disk_free_gb": 1800,
                "instances": [],
                "gpus": [gpu_payload],
                "local_claims": [],
            },
        )
        connection = self.fixture.database.connect()
        try:
            desired = connection.execute(
                "SELECT desired_mining FROM gpus WHERE gpu_uuid = ?",
                (gpu_uuid,),
            ).fetchone()[0]
        finally:
            connection.close()
        self.assertEqual(desired, 1)


class PricingLifecycleV4Tests(unittest.TestCase):
    def test_stopped_cost_is_entire_reserved_ssd_only(self) -> None:
        snapshot = {
            "engine_version": 4,
            "pricing_version": 7,
            "policy_version": 3,
            "model": "NVIDIA GeForce RTX 4090",
            "currency": "USD",
            "snapshot_at": 1.0,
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


class MixedFleetContractTests(unittest.TestCase):
    def test_scheduler_and_shared_contract_accept_mixed_generic_ubuntu(self) -> None:
        fixture = CoreFixture()
        try:
            uuids = fixture.add_host("rig-mixed", "abcd1234", 2)
            connection = fixture.database.connect()
            try:
                connection.execute(
                    "UPDATE gpus SET model = ? WHERE gpu_uuid = ?",
                    ("NVIDIA GeForce RTX 4080", uuids[0]),
                )
                connection.execute(
                    "UPDATE gpus SET model = ? WHERE gpu_uuid = ?",
                    ("NVIDIA GeForce RTX 4080 SUPER", uuids[1]),
                )
            finally:
                connection.close()
            contract = {
                "qualification_id": "qual-mixed",
                "template_id": "ubuntu-cuda",
                "template_version": "phase2b2",
                "cuda_version": "12.8.1",
                "image": "coresome/cuda-ubuntu:phase2b2",
                "image_digest": None,
                "gpu_model": "__MIXED__",
                "gpu_models": [
                    "NVIDIA GeForce RTX 4080",
                    "NVIDIA GeForce RTX 4080 SUPER",
                ],
                "gpu_count": 2,
                "driver_min": "580.0.0",
                "driver_max_exclusive": "581.0.0",
                "allow_shared_pcie": True,
                "allow_shared_iommu": True,
                "require_same_numa": False,
            }
            instance = fixture.core.scheduler.create_instance(
                {
                    "name": "mixed-ubuntu",
                    "image": "coresome/cuda-ubuntu:phase2b2",
                    "gpu_count": 2,
                    "gpu_uuids": uuids,
                    "vcpus": 12,
                    "memory_mb": 24 * 1024,
                    "disk_gb": 40,
                    "same_model_only": False,
                    "ssh_public_key": SSH_KEY,
                    "template_qualification": contract,
                }
            )
            self.assertEqual(
                {gpu["model"] for gpu in instance["gpus"]},
                {
                    "NVIDIA GeForce RTX 4080",
                    "NVIDIA GeForce RTX 4080 SUPER",
                },
            )
        finally:
            fixture.close()

    def test_restart_preserves_mixed_model_scope(self) -> None:
        fixture = CoreFixture()
        try:
            uuids = fixture.add_host("rig-mixed-restart", "abcd5678", 2)
            connection = fixture.database.connect()
            try:
                connection.execute(
                    "UPDATE gpus SET model = ? WHERE gpu_uuid = ?",
                    ("NVIDIA GeForce RTX 4080", uuids[0]),
                )
                connection.execute(
                    "UPDATE gpus SET model = ? WHERE gpu_uuid = ?",
                    ("NVIDIA GeForce RTX 4080 SUPER", uuids[1]),
                )
            finally:
                connection.close()
            contract = {
                "qualification_id": "qual-mixed-restart",
                "template_id": "ubuntu-cuda",
                "template_version": "phase2b2",
                "cuda_version": "12.8.1",
                "image": "coresome/cuda-ubuntu:phase2b2",
                "image_digest": None,
                "gpu_model": "__MIXED__",
                "gpu_models": [
                    "NVIDIA GeForce RTX 4080",
                    "NVIDIA GeForce RTX 4080 SUPER",
                ],
                "gpu_count": 2,
                "driver_min": "580.0.0",
                "driver_max_exclusive": "581.0.0",
                "allow_shared_pcie": True,
                "allow_shared_iommu": True,
                "require_same_numa": False,
            }
            instance = fixture.core.scheduler.create_instance(
                {
                    "name": "mixed-restart",
                    "image": "coresome/cuda-ubuntu:phase2b2",
                    "gpu_count": 2,
                    "gpu_uuids": uuids,
                    "vcpus": 12,
                    "memory_mb": 24 * 1024,
                    "disk_gb": 40,
                    "same_model_only": False,
                    "ssh_public_key": SSH_KEY,
                    "template_qualification": contract,
                }
            )
            connection = fixture.database.connect()
            try:
                allocation_id = connection.execute(
                    "SELECT allocation_id FROM instances WHERE id = ?",
                    (instance["id"],),
                ).fetchone()[0]
                connection.execute(
                    "UPDATE allocations SET status = 'RELEASED' WHERE id = ?",
                    (allocation_id,),
                )
                connection.execute(
                    "DELETE FROM gpu_claims WHERE allocation_id = ?",
                    (allocation_id,),
                )
                connection.execute(
                    "DELETE FROM allocation_ports WHERE allocation_id = ?",
                    (allocation_id,),
                )
                connection.execute(
                    """
                    UPDATE instances SET status = 'STOPPED',
                        stop_mode = 'storage_only', storage_state = 'RETAINED'
                    WHERE id = ?
                    """,
                    (instance["id"],),
                )
                connection.execute(
                    "UPDATE storage_allocations SET state = 'RETAINED' WHERE instance_id = ?",
                    (instance["id"],),
                )
                connection.executemany(
                    "UPDATE gpus SET state = 'MINING', desired_mining = 1 WHERE gpu_uuid = ?",
                    [(uuid,) for uuid in uuids],
                )
                connection.commit()
            finally:
                connection.close()
            restarted = fixture.core.scheduler.reserve_restart(instance["id"])
            self.assertEqual(restarted["status"], "STARTING")
            self.assertEqual(
                {gpu["model"] for gpu in restarted["gpus"]},
                {
                    "NVIDIA GeForce RTX 4080",
                    "NVIDIA GeForce RTX 4080 SUPER",
                },
            )
        finally:
            fixture.close()


class HostModelCacheTests(unittest.TestCase):
    def test_control_plane_cache_action_validates_ids_and_enqueues(self) -> None:
        fixture = CoreFixture()
        try:
            fixture.add_host("rig-cache", "cace1111", 1)
            requested = fixture.core.request_model_cache_action(
                "rig-cache",
                "verify",
                {"cache_ids": ["sdxl-base-1.0"], "full_checksum": True},
            )
            command = fixture.core.claim_command("rig-cache")
            self.assertIsNotNone(command)
            assert command is not None
            self.assertEqual(command["id"], requested["command_id"])
            self.assertEqual(command["kind"], "model_cache_verify")
            self.assertEqual(
                command["payload"]["cache_ids"], ["sdxl-base-1.0"]
            )
            self.assertTrue(command["payload"]["full"])
            with self.assertRaisesRegex(CoreError, "invalid identifier"):
                fixture.core.request_model_cache_action(
                    "rig-cache",
                    "verify",
                    {"cache_ids": ["../not-allowed"]},
                )
        finally:
            fixture.close()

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

    def test_resumed_sync_skips_already_verified_staging_file(self) -> None:
        payload = b"already verified staging artifact"
        manifest = self.manifest(payload)
        with tempfile.TemporaryDirectory() as temporary:
            cache = HostModelCache(
                {
                    "model_cache_dir": temporary,
                    "model_cache_budget_gib": 1,
                    "model_cache_min_free_gib": 0,
                }
            )
            destination = Path(temporary) / manifest["files"][0]["path"]
            destination.write_bytes(payload)
            part = destination.with_suffix(destination.suffix + ".part")
            part.write_bytes(b"stale partial")
            with mock.patch(
                "coresome.model_cache.urllib.request.urlopen"
            ) as opener:
                cache._download_file(
                    manifest, manifest["files"][0], destination, None
                )
            opener.assert_not_called()
            self.assertFalse(part.exists())
            self.assertEqual(destination.read_bytes(), payload)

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

    def test_interrupted_download_keeps_partial_for_resume(self) -> None:
        payload = b"resumable model bytes"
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
                }
            )

            def interrupted(_manifest, _item, destination, _progress):
                destination.parent.mkdir(parents=True, exist_ok=True)
                part = destination.with_suffix(destination.suffix + ".part")
                part.write_bytes(payload[:7])
                raise TimeoutError("network interrupted")

            with mock.patch.object(
                cache, "_download_file", side_effect=interrupted
            ):
                with self.assertRaises(TimeoutError):
                    cache.ensure(["test-model-7b"])
            staging = (
                cache_root
                / ".staging"
                / f"test-model-7b-{manifest['revision']}"
            )
            self.assertEqual(
                (staging / "model.safetensors.part").read_bytes(),
                payload[:7],
            )
            self.assertEqual(
                cache.verify()["entries"][0]["state"], "missing"
            )
            restarted = HostModelCache(
                {
                    "model_cache_dir": str(cache_root),
                    "model_cache_manifest_dir": str(manifests),
                    "model_cache_budget_gib": 1,
                    "model_cache_min_free_gib": 0,
                }
            )
            progress = restarted.verify()["entries"][0]["progress"]
            self.assertEqual(progress["state"], "paused")
            self.assertEqual(progress["bytes_downloaded"], 7)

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


class AgentModelCacheAsyncTests(unittest.TestCase):
    def test_reserved_agent_sync_reports_only_after_writes_stop(self) -> None:
        started = threading.Event()
        release = threading.Event()
        agent = object.__new__(Agent)
        agent.model_cache_sync_lock = threading.Lock()
        agent.model_cache_sync_thread = None
        agent.state = mock.Mock()
        agent.state.processed.return_value = None
        agent._report_result = mock.Mock()

        def run_import(_payload):
            started.set()
            self.assertTrue(release.wait(timeout=5))
            return {"state": "ready"}

        agent._run_reserved_model_import = mock.Mock(side_effect=run_import)
        command = {
            "id": "cmd-probe", "idempotency_key": "cache-probe",
            "kind": "model_cache_reserved_sync", "payload": {},
        }
        try:
            agent._handle_command(command)
            self.assertTrue(started.wait(timeout=2))
            agent._handle_command(command)
            agent._report_result.assert_not_called()
        finally:
            release.set()
            agent.model_cache_sync_thread.join(timeout=3)
        agent._run_reserved_model_import.assert_called_once()
        agent._report_result.assert_called_once_with(
            "cmd-probe", True, {"state": "ready", "cache_reservation_finished": True}, None,
        )
        with self.assertRaisesRegex(WorkloadError, "scheduler reservation"):
            agent._execute({"kind": "model_cache_sync", "payload": {}})


class CommercialModelAndThemeTests(unittest.TestCase):
    def setUp(self) -> None:
        self.fixture = CommercialFixture()

    def tearDown(self) -> None:
        self.fixture.close()

    def test_advanced_catalog_matches_live_qualified_scopes(self) -> None:
        connection = self.fixture.service._connection()
        try:
            models = {
                row["id"]: dict(row)
                for row in connection.execute(
                    "SELECT * FROM model_catalog WHERE id IN (?, ?, ?)",
                    (
                        "comfyui-image-sdxl-base-1.0",
                        "vllm-qwen2.5-7b-instruct",
                        "vllm-deepseek-r1-distill-qwen-7b",
                    ),
                ).fetchall()
            }
            sdxl = models["comfyui-image-sdxl-base-1.0"]
            self.assertEqual(sdxl["qualification_state"], "qualified")
            self.assertEqual(sdxl["cache_id"], "sdxl-base-1.0")
            self.assertEqual(sdxl["max_gpu_count"], 1)
            self.assertEqual(
                json.loads(sdxl["supported_gpu_models_json"]),
                [
                    "NVIDIA GeForce RTX 4080",
                    "NVIDIA GeForce RTX 4080 SUPER",
                    "NVIDIA GeForce RTX 4090",
                    "NVIDIA GeForce RTX 5080",
                ],
            )
            qwen = models["vllm-qwen2.5-7b-instruct"]
            self.assertEqual(qwen["qualification_state"], "qualified")
            self.assertEqual(json.loads(qwen["supported_gpu_models_json"]), ["NVIDIA GeForce RTX 4080 SUPER"])
            self.assertEqual((qwen["min_gpu_count"], qwen["max_gpu_count"]), (2, 2))
            deepseek = models["vllm-deepseek-r1-distill-qwen-7b"]
            self.assertEqual(deepseek["qualification_state"], "qualified")
            self.assertEqual(json.loads(deepseek["supported_gpu_models_json"]), ["NVIDIA GeForce RTX 4090"])
            self.assertEqual((deepseek["min_gpu_count"], deepseek["max_gpu_count"]), (1, 1))

            image_digest = (
                "sha256:04254f31e0b112fee70657a7d6c61667b112685893370ec7a1bda71454c2dfde"
            )
            overlay_digest = (
                "sha256:672efa9395fb011f075ab4e92087bd9e69563eabf0ea8752360119b7b0c3b951"
            )
            templates = {
                row["id"]: dict(row)
                for row in connection.execute(
                    "SELECT * FROM templates WHERE id IN ('comfyui-image', 'comfyui-video')"
                ).fetchall()
            }
            for template in templates.values():
                self.assertEqual(template["template_version"], "phase5s")
                self.assertEqual(template["registry_digest"], image_digest)
            rows = {
                (row["template_id"], row["host_id"]): row["image_digest"]
                for row in connection.execute(
                    "SELECT template_id, host_id, image_digest FROM template_qualifications WHERE template_id IN ('comfyui-image', 'comfyui-video')"
                ).fetchall()
            }
            for template_id in templates:
                self.assertEqual(rows[(template_id, "rig1")], image_digest)
                self.assertEqual(rows[(template_id, "rig2")], image_digest)
                self.assertEqual(rows[(template_id, "rig3")], overlay_digest)
                self.assertEqual(rows[(template_id, "rig4")], overlay_digest)
        finally:
            connection.close()

    def test_model_first_recommendations_require_live_cache_then_deploy(self) -> None:
        model_id = "vllm-qwen2.5-7b-instruct"
        connection = self.fixture.service._connection()
        try:
            connection.execute(
                """
                UPDATE model_catalog
                SET qualification_state = 'qualified',
                    supported_gpu_models_json = '[\"NVIDIA GeForce RTX 4090\"]',
                    min_gpu_count = 1,
                    max_gpu_count = 2
                WHERE id = ?
                """,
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
        initial = self.fixture.service.account_summary(
            self.fixture.customer_auth
        )
        self.assertEqual(initial["user"]["theme_preference"], "dark")
        with self.assertRaises(ServiceError) as caught:
            self.fixture.service.update_preferences(
                self.fixture.customer_auth, {"theme": "system"}
            )
        self.assertEqual(caught.exception.status, 400)
        self.assertEqual(caught.exception.code, "INVALID_THEME")

        connection = self.fixture.service.database.connect()
        try:
            with self.fixture.service.database.transaction(connection):
                connection.execute(
                    "UPDATE users SET theme_preference = 'system' WHERE id = ?",
                    (self.fixture.customer["id"],),
                )
        finally:
            connection.close()
        login = self.fixture.service.login(
            {
                "email": "customer-a@coresome.test",
                "password": "Customer-A-Password-42!",
            }
        )
        normalized = self.fixture.service.authenticate(login["session_token"])
        self.assertIsNotNone(normalized)
        assert normalized is not None
        self.assertEqual(normalized["user"]["theme_preference"], "dark")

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

    def test_theme_prepaint_is_external_for_strict_csp(self) -> None:
        root = Path(__file__).resolve().parents[1]
        commercial = (root / "web/index.html").read_text(encoding="utf-8")
        workspace = (root / "web/workspace/index.html").read_text(
            encoding="utf-8"
        )
        self.assertIn('<script src="/theme-init.js"></script>', commercial)
        self.assertIn(
            '<script src="/workspace-ui/theme-init.js"></script>', workspace
        )
        self.assertNotIn("localStorage.getItem", commercial)
        self.assertNotIn("localStorage.getItem", workspace)
        self.assertIn("Coresome — European GPU Cloud", commercial)
        self.assertIn('href="https://coresome.eu/"', commercial)
        self.assertIn('content="https://coresome.eu/og-coresome-eu.png"', commercial)
        self.assertIn('data-light="/favicon-light.svg"', commercial)
        self.assertIn('data-light="/workspace-ui/favicon-light.svg"', workspace)
        manifest = json.loads(
            (root / "web/public/site.webmanifest").read_text(encoding="utf-8")
        )
        self.assertEqual(manifest["short_name"], "Coresome")
        self.assertTrue((root / "web/public/og-coresome-eu.png").is_file())
        self.assertTrue(
            (root / "web/src/brand/coresome-eu-horizontal-dark.svg").is_file()
        )
        for relative in (
            "web/public/theme-init.js",
            "web/workspace/public/theme-init.js",
        ):
            script = (root / relative).read_text(encoding="utf-8")
            self.assertIn("document.documentElement.dataset.theme", script)
            self.assertIn('pref = "dark"', script)
            self.assertNotIn("system", script)
            self.assertNotIn("prefers-color-scheme", script)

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

    def test_resource_limits_follow_selected_gpu_vram_on_future_heterogeneous_host(self) -> None:
        template_gpu = copy.deepcopy(
            self.fixture.infra.overview_data["gpus"][0]
        )
        host = dict(self.fixture.infra.overview_data["hosts"][0])
        host.update(
            {
                "host_id": "future-rig",
                "name": "Future Rig",
                "hostname": "future-rig",
                "usable_vcpus": 32,
                "usable_memory_mb": 64 * 1024,
                "memory_total_mb": 96 * 1024,
                "memory_available_mb": 80 * 1024,
                "storage": {
                    "remaining_uncommitted_bytes": 800 * 1024**3,
                    "customer_reserved_bytes": 0,
                },
            }
        )
        gpus = []
        for uuid, model, vram_mb in (
            (
                "GPU-future-3090",
                "NVIDIA GeForce RTX 3090",
                24564,
            ),
            (
                "GPU-future-3060",
                "NVIDIA GeForce RTX 3060",
                12288,
            ),
        ):
            gpu = copy.deepcopy(template_gpu)
            gpu.update(
                {
                    "uuid": uuid,
                    "host_id": "future-rig",
                    "host_name": "Future Rig",
                    "model": model,
                    "vram_mb": vram_mb,
                    "state": "MINING",
                    "instance_id": None,
                    "commercial_qualified": True,
                    "health_status": "ok",
                }
            )
            gpus.append(gpu)
        overview = {
            "hosts": [host],
            "gpus": gpus,
            "instances": [],
            "summary": {"hosts_total": 1, "hosts_online": 1},
        }
        connection = self.fixture.service._connection()
        try:
            policy = self.fixture.service._standard_policy(connection)
        finally:
            connection.close()
        offer = {
            "host_id": "future-rig",
            "model": "NVIDIA GeForce RTX 3060",
            "pricing_mode": "single_model",
            "gpu_models_json": "[]",
        }
        limits = self.fixture.service._host_fair_share_limits(
            overview,
            "future-rig",
            1,
            policy,
            selected_gpu_uuids=["GPU-future-3060"],
        )
        self.assertEqual(limits["standard_memory_gib_per_gpu"], 12)
        self.assertEqual(limits["maximum_memory_gib_per_gpu"], 12)
        self.assertEqual(
            self.fixture.service._offer_candidate_gpu_uuids(
                overview, offer, policy, 1
            ),
            ["GPU-future-3060"],
        )

    def test_capacity_model_advertises_all_twenty_gpus_and_supported_counts(self) -> None:
        template_gpu = copy.deepcopy(self.fixture.infra.overview_data["gpus"][0])
        hosts = []
        gpus = []
        specifications = [
            (
                "rig1",
                "Bistrița, Romania",
                31,
                115979,
                ["NVIDIA GeForce RTX 4080"]
                + ["NVIDIA GeForce RTX 4080 SUPER"] * 3,
            ),
            (
                "rig2",
                "Bistrița, Romania",
                42,
                112918,
                ["NVIDIA GeForce RTX 4090"] * 5,
            ),
            (
                "rig3",
                "Bistrița, Romania",
                43,
                113111,
                ["NVIDIA GeForce RTX 5080"] * 6,
            ),
            (
                "rig4",
                "Năsăud, Romania",
                43,
                113389,
                ["NVIDIA GeForce RTX 5080"] * 5,
            ),
        ]
        for host_id, location, cpu, memory, models in specifications:
            hosts.append(
                {
                    "host_id": host_id,
                    "name": host_id,
                    "hostname": host_id,
                    "location": location,
                    "status": "ONLINE",
                    "agent_version": "0.3.2",
                    "last_seen": "2026-12-19T00:00:00Z",
                    "usable_vcpus": cpu,
                    "usable_memory_mb": memory,
                    "memory_total_mb": 128000,
                    "memory_available_mb": 121000,
                    "disk_free_gb": 1700,
                    "storage": {
                        "remaining_uncommitted_bytes": 1500 * 1024**3,
                        "customer_reserved_bytes": 0,
                    },
                    "model_cache": {},
                }
            )
            for index, model in enumerate(models, 1):
                gpu = copy.deepcopy(template_gpu)
                gpu.update(
                    {
                        "uuid": f"GPU-{host_id}-{index}",
                        "host_id": host_id,
                        "host_name": host_id,
                        "model": model,
                        "vram_mb": 16384 if "5080" in model or "4080" in model else 24564,
                        "driver_version": "580.196.07" if host_id == "rig4" else "580.178.04",
                        "state": "MINING",
                        "instance_id": None,
                        "commercial_qualified": True,
                        "health_status": "ok",
                        "orphaned_local_claim": False,
                    }
                )
                gpus.append(gpu)
        self.fixture.infra.overview_data.update(
            {
                "hosts": hosts,
                "gpus": gpus,
                "instances": [],
                "summary": {
                    "hosts_total": 4,
                    "hosts_online": 4,
                    "gpus_total": 20,
                    "gpus_available": 20,
                    "gpus_mining": 20,
                    "gpus_rented": 0,
                    "instances_active": 0,
                },
            }
        )
        catalog = self.fixture.service.public_offers()
        offers = catalog["offers"]
        self.assertEqual(len(offers), 4)
        self.assertEqual(
            catalog["fleet"],
            {
                "qualified_gpu_count": 20,
                "available_gpu_count": 20,
                "hosts_with_offers": 4,
            },
        )
        self.assertEqual(sum(offer["available_count"] for offer in offers), 20)
        self.assertEqual(
            {offer["model"] for offer in offers},
            {
                "RTX 4080 Series",
                "NVIDIA GeForce RTX 4090",
                "NVIDIA GeForce RTX 5080",
            },
        )
        self.assertNotIn("Mixed NVIDIA GPUs", catalog["filters"]["models"])
        self.assertNotIn(
            "NVIDIA GeForce RTX 4080", catalog["filters"]["models"]
        )
        self.assertNotIn(
            "NVIDIA GeForce RTX 4080 SUPER", catalog["filters"]["models"]
        )
        series = next(
            offer for offer in offers if offer["model"] == "RTX 4080 Series"
        )
        self.assertEqual(series["pricing_mode"], "mixed_rates")
        self.assertEqual(series["available_count"], 4)
        self.assertEqual(series["hardware_qualified_count"], 4)
        self.assertEqual(series["supported_gpu_counts"], [1, 2, 3, 4])
        self.assertEqual(
            series["gpu_models"],
            [
                "NVIDIA GeForce RTX 4080",
                "NVIDIA GeForce RTX 4080 SUPER",
            ],
        )
        series_one_quote = self.fixture.service.pricing_quote(
            series["id"], "ubuntu-cuda", gpu_count=1, storage_gb=20
        )
        self.assertAlmostEqual(
            series_one_quote["totals"]["per_hour_usd"], 0.18, places=8
        )
        self.assertEqual(
            [gpu["model"] for gpu in series_one_quote["gpu_breakdown"]],
            ["NVIDIA GeForce RTX 4080"],
        )
        series_two_quote = self.fixture.service.pricing_quote(
            series["id"], "ubuntu-cuda", gpu_count=2, storage_gb=40
        )
        self.assertAlmostEqual(
            series_two_quote["totals"]["per_hour_usd"], 0.38, places=8
        )
        self.assertEqual(
            sorted(gpu["model"] for gpu in series_two_quote["gpu_breakdown"]),
            [
                "NVIDIA GeForce RTX 4080",
                "NVIDIA GeForce RTX 4080 SUPER",
            ],
        )
        series_three_quote = self.fixture.service.pricing_quote(
            series["id"], "ubuntu-cuda", gpu_count=3, storage_gb=60
        )
        self.assertAlmostEqual(
            series_three_quote["totals"]["per_hour_usd"], 0.58, places=8
        )
        self.assertEqual(len(series_three_quote["gpu_breakdown"]), 3)
        rig1_host = next(host for host in hosts if host["host_id"] == "rig1")
        rig1_host["model_cache"] = {
            "budget_bytes": 200 * 1024**3,
            "used_bytes": 10 * 1024**3,
            "free_bytes": 190 * 1024**3,
            "entries": [
                {"cache_id": "qwen3-14b-awq", "state": "ready"}
            ],
        }
        super_configuration_id = (
            "mc-phase3d-vllm-qwen3-14b-awq-rig1-4080-super-single"
        )
        exact_super_quote = self.fixture.service.pricing_quote(
            series["id"],
            "vllm-cuda",
            gpu_count=1,
            storage_gb=20,
            model_configuration_id=super_configuration_id,
        )
        self.assertAlmostEqual(
            exact_super_quote["totals"]["per_hour_usd"], 0.20, places=8
        )
        self.assertEqual(
            [gpu["model"] for gpu in exact_super_quote["gpu_breakdown"]],
            ["NVIDIA GeForce RTX 4080 SUPER"],
        )
        super_dp2_configuration_id = (
            "mc-phase3d-vllm-qwen3-14b-awq-rig1-4080-super-2g-dp2"
        )
        super_dp2_constraints = self.fixture.service.configuration_constraints(
            series["id"],
            "vllm-dp-cuda",
            2,
            model_configuration_id=super_dp2_configuration_id,
        )
        self.assertAlmostEqual(
            super_dp2_constraints["quote"]["totals"]["per_hour_usd"],
            0.40,
            places=8,
        )
        self.assertEqual(
            {
                gpu["model"]
                for gpu in super_dp2_constraints["gpu_breakdown"]
            },
            {"NVIDIA GeForce RTX 4080 SUPER"},
        )

        model_catalog = self.fixture.service.public_models()
        vllm_model = next(
            model
            for model in model_catalog["models"]
            if model["id"] == "vllm-qwen3-14b-awq"
        )
        rig1_configs = [
            item
            for item in vllm_model["configurations"]
            if item["offer_id"] == series["id"]
        ]
        self.assertTrue(rig1_configs)
        self.assertTrue(
            any(
                item["gpu_model"] == "NVIDIA GeForce RTX 4080 SUPER"
                and item["configuration_id"] == super_configuration_id
                and abs(item["hourly_usd"] - 0.20) < 0.00000001
                for item in rig1_configs
            )
        )
        self.assertTrue(
            any(
                item["gpu_model"] == "NVIDIA GeForce RTX 4080"
                and abs(item["hourly_usd"] - 0.18) < 0.00000001
                for item in rig1_configs
            )
        )

        super_gpus = [
            gpu
            for gpu in gpus
            if gpu["host_id"] == "rig1"
            and gpu["model"] == "NVIDIA GeForce RTX 4080 SUPER"
        ]
        for unavailable in super_gpus[:2]:
            unavailable["state"] = "RENTED"
        with self.assertRaises(ServiceError) as unavailable_runtime:
            self.fixture.service.pricing_quote(
                series["id"],
                "vllm-dp-cuda",
                gpu_count=2,
                storage_gb=40,
                model_configuration_id=super_dp2_configuration_id,
            )
        self.assertEqual(
            unavailable_runtime.exception.code, "OFFER_CHANGED"
        )
        for restored in super_gpus[:2]:
            restored["state"] = "MINING"

        exact_key = self.fixture.service.add_ssh_key(
            self.fixture.customer_auth,
            {"name": "exact-super", "public_key": SSH_KEY},
        )
        exact_deployment = self.fixture.service.deploy_instance(
            self.fixture.customer_auth,
            {
                "name": "exact-rig1-super-model-first",
                "offer_id": series["id"],
                "template_id": "vllm-cuda",
                "model_id": "vllm-qwen3-14b-awq",
                "model_configuration_id": super_configuration_id,
                "gpu_count": 1,
                "storage_gb": 20,
                "ssh_key_id": exact_key["id"],
                "expected_pricing_version": exact_super_quote[
                    "pricing_version"
                ],
                "expected_policy_version": exact_super_quote[
                    "policy_version"
                ],
                "expected_hourly_usd": exact_super_quote["totals"][
                    "per_hour_usd"
                ],
            },
            idempotency_key="exact-rig1-super-deploy",
        )
        exact_create = next(
            call
            for call in reversed(self.fixture.infra.calls)
            if call[0] == "create"
        )[1]
        self.assertEqual(len(exact_create["gpu_uuids"]), 1)
        exact_gpu = next(
            gpu
            for gpu in gpus
            if gpu["uuid"] == exact_create["gpu_uuids"][0]
        )
        self.assertEqual(exact_gpu["model"], "NVIDIA GeForce RTX 4080 SUPER")
        self.assertAlmostEqual(
            exact_deployment["pricing"]["totals"]["per_hour_usd"],
            0.20,
            places=8,
        )
        self.assertEqual(
            exact_deployment["gpu"]["models"],
            [
                {
                    "model": "NVIDIA GeForce RTX 4080 SUPER",
                    "count": 1,
                    "vram_per_gpu_mb": 16384,
                }
            ],
        )
        # Test the independent four-GPU quote from a clean host state after
        # verifying the exact model-first deployment above.
        self.fixture.infra.instances.clear()

        mixed_quote = self.fixture.service.pricing_quote(
            series["id"], "ubuntu-cuda", gpu_count=4, storage_gb=80
        )
        self.assertAlmostEqual(
            mixed_quote["totals"]["per_hour_usd"], 0.78, places=8
        )
        self.assertEqual(mixed_quote["configuration"]["vcpus"], 28)
        self.assertEqual(mixed_quote["configuration"]["memory_mb"], 64 * 1024)
        self.assertEqual(len(mixed_quote["gpu_breakdown"]), 4)
        mixed_deployment = self.fixture.service.deploy_instance(
            self.fixture.customer_auth,
            {
                "name": "mixed-rig1-four",
                "offer_id": series["id"],
                "template_id": "ubuntu-cuda",
                "gpu_count": 4,
                "storage_gb": 80,
                "vcpus": 28,
                "memory_mb": 64 * 1024,
                "expected_vcpus": 28,
                "expected_memory_mb": 64 * 1024,
                "ssh_key_id": exact_key["id"],
                "expected_pricing_version": mixed_quote["pricing_version"],
                "expected_policy_version": mixed_quote["policy_version"],
                "expected_hourly_usd": mixed_quote["totals"]["per_hour_usd"],
            },
            idempotency_key="mixed-rig1-four-deploy",
        )
        mixed_create = next(
            call
            for call in reversed(self.fixture.infra.calls)
            if call[0] == "create"
        )[1]
        self.assertEqual(len(mixed_create["gpu_uuids"]), 4)
        self.assertFalse(mixed_create["same_model_only"])
        selected_models = {
            next(gpu["model"] for gpu in gpus if gpu["uuid"] == gpu_uuid)
            for gpu_uuid in mixed_create["gpu_uuids"]
        }
        self.assertEqual(
            selected_models,
            {"NVIDIA GeForce RTX 4080", "NVIDIA GeForce RTX 4080 SUPER"},
        )
        self.assertAlmostEqual(
            mixed_deployment["pricing"]["totals"]["per_hour_usd"],
            0.78,
            places=8,
        )
        self.assertEqual(
            mixed_deployment["gpu"]["model"], "RTX 4080 Series"
        )
        self.assertEqual(
            {
                item["model"]: item["count"]
                for item in mixed_deployment["gpu"]["models"]
            },
            {
                "NVIDIA GeForce RTX 4080": 1,
                "NVIDIA GeForce RTX 4080 SUPER": 3,
            },
        )
        self.assertEqual(
            mixed_deployment["gpu"]["aggregate_vram_mb"], 64 * 1024
        )
        connection = self.fixture.service._connection()
        try:
            stored_deployment = connection.execute(
                "SELECT gpu_uuids_json, pricing_json FROM deployments WHERE id = ?",
                (mixed_deployment["id"],),
            ).fetchone()
        finally:
            connection.close()
        stored_uuids = json.loads(stored_deployment["gpu_uuids_json"])
        stored_pricing = json.loads(stored_deployment["pricing_json"])
        stored_components = stored_pricing["mixed_components"]
        self.assertEqual(
            sorted(stored_uuids),
            sorted(item["gpu_uuid"] for item in stored_components),
        )
        self.assertEqual(
            {
                item["model"]
                for item in stored_components
                if item["gpu_uuid"] in stored_uuids
            },
            {
                "NVIDIA GeForce RTX 4080",
                "NVIDIA GeForce RTX 4080 SUPER",
            },
        )
        self.assertEqual(
            mixed_deployment["pricing"]["configuration"]["vcpus"], 28
        )
        self.assertEqual(
            mixed_deployment["pricing"]["configuration"]["memory_mb"],
            64 * 1024,
        )

        rig2_4090 = next(
            offer
            for offer in offers
            if offer["model"] == "NVIDIA GeForce RTX 4090"
        )
        self.assertEqual(rig2_4090["max_gpu_count"], 5)
        rig2_quote = self.fixture.service.pricing_quote(
            rig2_4090["id"], "ubuntu-cuda", gpu_count=5, storage_gb=100
        )
        self.assertEqual(rig2_quote["configuration"]["vcpus"], 40)
        self.assertEqual(
            rig2_quote["configuration"]["memory_mb"], 21 * 5 * 1024
        )
        self.assertAlmostEqual(
            rig2_quote["totals"]["per_hour_usd"], 1.75, places=8
        )
        with self.assertRaises(Exception):
            self.fixture.service.pricing_quote(
                rig2_4090["id"], "pytorch-cuda", gpu_count=5, storage_gb=100
            )
        rig3_5080 = next(
            offer
            for offer in offers
            if offer["model"] == "NVIDIA GeForce RTX 5080"
            and offer["max_gpu_count"] == 6
        )
        rig3_quote = self.fixture.service.pricing_quote(
            rig3_5080["id"], "ubuntu-cuda", gpu_count=6, storage_gb=120
        )
        self.assertEqual(rig3_quote["configuration"]["vcpus"], 42)
        self.assertEqual(
            rig3_quote["configuration"]["memory_mb"], 16 * 6 * 1024
        )
        self.assertAlmostEqual(
            rig3_quote["totals"]["per_hour_usd"], 1.62, places=8
        )


if __name__ == "__main__":
    unittest.main()
