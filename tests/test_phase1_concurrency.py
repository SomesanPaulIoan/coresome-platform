from __future__ import annotations

import concurrent.futures
import sqlite3
import tempfile
import time
import unittest
from unittest import mock
from collections import defaultdict
from pathlib import Path

from coresome.common import utc_now
from coresome.core import CoreError, Orchestrator
from coresome.database import Database
from coresome.scheduler import ConflictError, NoCapacityError, SchedulingError
from coresome.state import AgentState
from coresome.workloads import InstancesManager, WorkloadError

from tests.test_phase1_core import CoreFixture, MIGRATIONS, SSH_KEY


GIB = 1024**3
ACTIVE_INSTANCE_STATES = (
    "PROVISIONING",
    "READY",
    "STOPPING",
    "STOPPED",
    "STARTING",
    "TERMINATING",
    "INTERRUPTED",
)


def request_payload(
    index: int | str,
    *,
    gpu_count: int = 1,
    **overrides,
) -> dict:
    payload = {
        "name": f"concurrency-{index}",
        "image": "coresome/cuda-ubuntu:phase1",
        "gpu_count": gpu_count,
        "vcpus": 2,
        "memory_mb": 2048,
        "storage_gb": 10,
        "ssh_public_key": SSH_KEY,
        "idempotency_key": f"concurrency-{index}",
    }
    payload.update(overrides)
    return payload


def configure_host_capacity(
    fixture: CoreFixture,
    host_id: str,
    *,
    cpu_threads: int = 44,
    memory_total_mb: int = 128000,
    memory_available_mb: int | None = None,
    cpu_load_1m: float = 0.0,
    uncommitted_gib: int = 1750,
) -> None:
    gpus = [
        gpu
        for gpu in fixture.core.overview()["gpus"]
        if gpu["host_id"] == host_id
    ]
    reserve = 50
    fixture.core.heartbeat(
        host_id,
        {
            "hostname": host_id,
            "agent_version": "test",
            "cpu_model": "test-cpu",
            "cpu_threads": cpu_threads,
            "memory_total_mb": memory_total_mb,
            "memory_available_mb": memory_available_mb or memory_total_mb,
            "cpu_load_1m": cpu_load_1m,
            "disk_total_gb": uncommitted_gib + reserve + 1000,
            "disk_free_gb": uncommitted_gib + reserve,
            "network": {"tailscale_ip": "100.64.0.1"},
            "instances": [],
            "storage": {
                "physical_total_bytes": (
                    uncommitted_gib + reserve + 1000
                )
                * GIB,
                "physical_available_bytes": (
                    uncommitted_gib + reserve
                )
                * GIB,
                "root_used_bytes": 1000 * GIB,
                "remaining_uncommitted_bytes": uncommitted_gib * GIB,
                "customer_reserved_bytes": 0,
                "customer_actual_bytes": 0,
                "customer_materialized_bytes": 0,
                "unmaterialized_reserved_bytes": 0,
                "unused_reserved_bytes": 0,
                "infrastructure_used_bytes": 0,
            },
            "gpus": [
                {
                    "uuid": gpu["uuid"],
                    "alias": gpu["alias"],
                    "pci_bus_id": gpu["pci_bus_id"],
                    "model": gpu["model"],
                    "vram_mb": gpu["vram_mb"],
                    "driver_version": "test",
                    "temperature_c": 50,
                    "power_draw_w": 100,
                    "power_limit_w": 320,
                    "health": {"status": "ok", "detail": ""},
                    "mining_enabled": True,
                    "mining_active": True,
                    "hashrate_hs": 200e12,
                    "accepted_shares": 1,
                    "rejected_shares": 0,
                }
                for gpu in gpus
            ],
        },
    )


def allocate_result(
    fixture: CoreFixture, payload: dict
) -> tuple[str, dict | str]:
    try:
        return "ok", fixture.core.scheduler.create_instance(payload)
    except (NoCapacityError, ConflictError, SchedulingError) as error:
        return "error", type(error).__name__


class AllocationInvariantMixin:
    def assert_allocation_invariants(self, fixture: CoreFixture) -> None:
        connection = fixture.database.connect()
        try:
            active_rows = connection.execute(
                f"""
                SELECT i.*, h.usable_vcpus, h.usable_memory_mb,
                       h.storage_uncommitted_bytes
                FROM instances i
                JOIN hosts h ON h.host_id = i.host_id
                WHERE i.status IN ({','.join('?' for _ in ACTIVE_INSTANCE_STATES)})
                """,
                ACTIVE_INSTANCE_STATES,
            ).fetchall()
            usage: dict[str, dict[str, int]] = defaultdict(
                lambda: {
                    "vcpus": 0,
                    "memory_mb": 0,
                    "storage_bytes": 0,
                    "gpus": 0,
                }
            )
            for row in active_rows:
                host_usage = usage[row["host_id"]]
                host_usage["vcpus"] += int(row["vcpus"])
                host_usage["memory_mb"] += int(row["memory_mb"])
                host_usage["storage_bytes"] += int(row["storage_bytes"])
                host_usage["gpus"] += int(row["gpu_count"])
                self.assertLessEqual(
                    host_usage["vcpus"], int(row["usable_vcpus"])
                )
                self.assertLessEqual(
                    host_usage["memory_mb"],
                    int(row["usable_memory_mb"]),
                )
                uncommitted = int(row["storage_uncommitted_bytes"])
                if uncommitted:
                    self.assertLessEqual(
                        host_usage["storage_bytes"], uncommitted
                    )

            duplicate_gpus = connection.execute(
                f"""
                SELECT ig.gpu_uuid, COUNT(*) AS count
                FROM instance_gpus ig
                JOIN instances i ON i.id = ig.instance_id
                WHERE i.status IN ({','.join('?' for _ in ACTIVE_INSTANCE_STATES)})
                GROUP BY ig.gpu_uuid
                HAVING count > 1
                """,
                ACTIVE_INSTANCE_STATES,
            ).fetchall()
            self.assertEqual(duplicate_gpus, [])

            claim_mismatches = connection.execute(
                f"""
                SELECT i.id, i.gpu_count, COUNT(c.gpu_uuid) AS claims
                FROM instances i
                LEFT JOIN gpu_claims c ON c.allocation_id = i.allocation_id
                WHERE i.status IN ({','.join('?' for _ in ACTIVE_INSTANCE_STATES)})
                GROUP BY i.id
                HAVING claims != i.gpu_count
                """,
                ACTIVE_INSTANCE_STATES,
            ).fetchall()
            self.assertEqual(claim_mismatches, [])

            duplicate_ports = connection.execute(
                f"""
                SELECT host_id, ssh_port, COUNT(*) AS count
                FROM instances
                WHERE status IN ({','.join('?' for _ in ACTIVE_INSTANCE_STATES)})
                  AND ssh_port IS NOT NULL
                GROUP BY host_id, ssh_port
                HAVING count > 1
                """,
                ACTIVE_INSTANCE_STATES,
            ).fetchall()
            self.assertEqual(duplicate_ports, [])
        finally:
            connection.close()


class ConcurrencyAndRecoveryTests(
    AllocationInvariantMixin, unittest.TestCase
):
    def setUp(self) -> None:
        self.fixture = CoreFixture()

    def tearDown(self) -> None:
        self.fixture.close()

    def test_two_customers_requesting_same_gpu_simultaneously(self) -> None:
        self.fixture.add_host("rig-same", "a1a1a1a1", 1)
        gpu_uuid = self.fixture.core.overview()["gpus"][0]["uuid"]
        payloads = [
            request_payload(
                index,
                gpu_uuids=[gpu_uuid],
                preferred_host="rig-same",
            )
            for index in range(2)
        ]
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            results = list(
                pool.map(
                    lambda payload: allocate_result(
                        self.fixture, payload
                    ),
                    payloads,
                )
            )
        self.assertEqual(
            sorted(result[0] for result in results), ["error", "ok"]
        )
        connection = self.fixture.database.connect()
        try:
            self.assertEqual(
                connection.execute(
                    "SELECT COUNT(*) FROM gpu_claims"
                ).fetchone()[0],
                1,
            )
        finally:
            connection.close()
        self.assert_allocation_invariants(self.fixture)

    def test_one_hundred_concurrent_requests_for_five_gpus(self) -> None:
        self.fixture.add_host("rig-hundred", "b2b2b2b2", 5)

        def invoke(index: int) -> tuple[str, dict | str]:
            return allocate_result(
                self.fixture, request_payload(index)
            )

        with concurrent.futures.ThreadPoolExecutor(
            max_workers=32
        ) as pool:
            results = list(pool.map(invoke, range(100)))
        successes = [result for result in results if result[0] == "ok"]
        self.assertEqual(len(successes), 5)
        ports = {result[1]["ssh"]["port"] for result in successes}
        self.assertEqual(len(ports), 5)
        self.assert_allocation_invariants(self.fixture)

    def test_one_thousand_simulated_concurrent_allocations(self) -> None:
        self.fixture.add_host("rig-thousand", "c3c3c3c3", 5)

        def invoke(index: int) -> tuple[str, dict | str]:
            return allocate_result(
                self.fixture, request_payload(index)
            )

        with concurrent.futures.ThreadPoolExecutor(
            max_workers=64
        ) as pool:
            results = list(pool.map(invoke, range(1000)))
        successes = [result for result in results if result[0] == "ok"]
        self.assertEqual(len(successes), 5)
        connection = self.fixture.database.connect()
        try:
            self.assertEqual(
                connection.execute(
                    "SELECT COUNT(*) FROM gpu_claims"
                ).fetchone()[0],
                5,
            )
            self.assertEqual(
                connection.execute(
                    "SELECT COUNT(*) FROM allocations"
                ).fetchone()[0],
                5,
            )
        finally:
            connection.close()
        self.assert_allocation_invariants(self.fixture)

    def test_concurrent_multigpu_requests_exceeding_capacity(self) -> None:
        self.fixture.add_host("rig-multi-race", "d4d4d4d4", 5)
        payloads = [
            request_payload("a", gpu_count=4),
            request_payload("b", gpu_count=3),
        ]
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            results = list(
                pool.map(
                    lambda payload: allocate_result(
                        self.fixture, payload
                    ),
                    payloads,
                )
            )
        successes = [result for result in results if result[0] == "ok"]
        self.assertEqual(len(successes), 1)
        self.assertEqual(
            successes[0][1]["gpu_count"],
            len(successes[0][1]["gpus"]),
        )
        self.assert_allocation_invariants(self.fixture)

    def test_requests_are_placed_on_sufficient_single_host(self) -> None:
        self.fixture.add_host("rig-small-3", "e5e5e5e5", 3)
        self.fixture.add_host("rig-large-5", "f6f6f6f6", 5)
        placed = self.fixture.core.scheduler.create_instance(
            request_payload("four", gpu_count=4)
        )
        self.assertEqual(placed["host_id"], "rig-large-5")
        self.assertEqual(len(placed["gpus"]), 4)
        self.assertEqual(
            {gpu["host_id"] for gpu in placed["gpus"]},
            {"rig-large-5"},
        )
        with self.assertRaises(NoCapacityError):
            self.fixture.core.scheduler.create_instance(
                request_payload("eight", gpu_count=6)
            )
        self.assert_allocation_invariants(self.fixture)

    def test_concurrent_ram_and_ssd_reservations_do_not_overcommit(self) -> None:
        self.fixture.add_host("rig-resource-race", "a7a7a7a7", 5)
        configure_host_capacity(
            self.fixture,
            "rig-resource-race",
            cpu_threads=44,
            memory_total_mb=128000,
            uncommitted_gib=250,
        )

        def invoke(index: int) -> tuple[str, dict | str]:
            return allocate_result(
                self.fixture,
                request_payload(
                    index,
                    vcpus=8,
                    memory_mb=23000,
                    storage_gb=45,
                ),
            )

        with concurrent.futures.ThreadPoolExecutor(
            max_workers=16
        ) as pool:
            results = list(pool.map(invoke, range(12)))
        self.assertEqual(
            sum(result[0] == "ok" for result in results), 5
        )
        connection = self.fixture.database.connect()
        try:
            totals = connection.execute(
                """
                SELECT SUM(vcpus), SUM(memory_mb), SUM(storage_bytes)
                FROM instances
                WHERE status = 'PROVISIONING'
                """
            ).fetchone()
        finally:
            connection.close()
        self.assertEqual(totals[0], 40)
        self.assertEqual(totals[1], 115000)
        self.assertEqual(totals[2], 225 * GIB)
        self.assert_allocation_invariants(self.fixture)

    def test_storage_exceeding_physical_or_fair_share_is_rejected(self) -> None:
        self.fixture.add_host("rig-storage-limit", "b8b8b8b8", 5)
        configure_host_capacity(
            self.fixture,
            "rig-storage-limit",
            uncommitted_gib=100,
        )
        with self.assertRaises(NoCapacityError):
            self.fixture.core.scheduler.create_instance(
                request_payload("physical", storage_gb=101)
            )
        with self.assertRaises(NoCapacityError):
            self.fixture.core.scheduler.create_instance(
                request_payload("fair-share", storage_gb=21)
            )
        connection = self.fixture.database.connect()
        try:
            self.assertEqual(
                connection.execute(
                    "SELECT COUNT(*) FROM gpu_claims"
                ).fetchone()[0],
                0,
            )
        finally:
            connection.close()

    def test_actual_memory_and_cpu_pressure_reduce_usable_capacity(self) -> None:
        self.fixture.add_host("rig-pressure", "b9b9b9b9", 1)
        configure_host_capacity(
            self.fixture,
            "rig-pressure",
            cpu_threads=24,
            memory_total_mb=128000,
            memory_available_mb=12000,
            cpu_load_1m=8.0,
            uncommitted_gib=100,
        )
        host = self.fixture.core.overview()["hosts"][0]
        self.assertEqual(host["usable_vcpus"], 12)
        self.assertEqual(host["usable_memory_mb"], 3808)
        with self.assertRaises(NoCapacityError):
            self.fixture.core.scheduler.create_instance(
                request_payload(
                    "pressure-over-memory",
                    gpu_count=1,
                    vcpus=8,
                    memory_mb=4000,
                    storage_gb=10,
                )
            )

    def test_concurrent_duplicate_idempotency_key_returns_one_instance(self) -> None:
        self.fixture.add_host("rig-idempotent", "c9c9c9c9", 2)
        payload = request_payload("same", idempotency_key="identical-key")

        def invoke(_: int) -> dict:
            return self.fixture.core.scheduler.create_instance(payload)

        with concurrent.futures.ThreadPoolExecutor(
            max_workers=20
        ) as pool:
            instances = list(pool.map(invoke, range(20)))
        self.assertEqual(len({item["id"] for item in instances}), 1)
        connection = self.fixture.database.connect()
        try:
            self.assertEqual(
                connection.execute(
                    "SELECT COUNT(*) FROM instances"
                ).fetchone()[0],
                1,
            )
            self.assertEqual(
                connection.execute(
                    "SELECT COUNT(*) FROM gpu_claims"
                ).fetchone()[0],
                1,
            )
        finally:
            connection.close()

    def test_provisioning_failure_rolls_back_all_resources(self) -> None:
        self.fixture.add_host("rig-fail-clean", "dada0001", 1)
        created = self.fixture.core.scheduler.create_instance(
            request_payload("failure")
        )
        prepare = self.fixture.core.claim_command("rig-fail-clean")
        self.fixture.core.command_result(
            "rig-fail-clean",
            prepare["id"],
            success=True,
            result={"prepared_at": utc_now(), "latencies_s": {}},
            error=None,
        )
        provision = self.fixture.core.claim_command("rig-fail-clean")
        self.fixture.core.command_result(
            "rig-fail-clean",
            provision["id"],
            success=False,
            result={},
            error="image failed",
        )
        failed = self.fixture.core.scheduler.get_instance(created["id"])
        self.assertEqual(failed["status"], "FAILED")
        self.assertEqual(failed["billable_gpu_seconds"], 0)
        cleanup = self.fixture.core.claim_command("rig-fail-clean")
        self.assertEqual(cleanup["kind"], "cleanup_allocation")
        self.fixture.core.command_result(
            "rig-fail-clean",
            cleanup["id"],
            success=True,
            result={"mining_recovered": True, "latencies_s": {}},
            error=None,
        )
        self.assert_allocation_invariants(self.fixture)
        replacement = self.fixture.core.scheduler.create_instance(
            request_payload("replacement")
        )
        self.assertEqual(replacement["host_id"], "rig-fail-clean")

    def test_customer_termination_during_provisioning_is_fenced(self) -> None:
        self.fixture.add_host("rig-terminate-race", "eaea0002", 1)
        created = self.fixture.core.scheduler.create_instance(
            request_payload("terminate-during-prepare")
        )
        prepare = self.fixture.core.claim_command("rig-terminate-race")
        self.assertEqual(prepare["kind"], "prepare_gpus")
        self.fixture.core.request_terminate(created["id"])
        self.fixture.core.command_result(
            "rig-terminate-race",
            prepare["id"],
            success=True,
            result={"prepared_at": utc_now(), "latencies_s": {}},
            error=None,
        )
        self.assertEqual(
            self.fixture.core.scheduler.get_instance(created["id"])[
                "status"
            ],
            "TERMINATING",
        )
        termination = self.fixture.core.claim_command(
            "rig-terminate-race"
        )
        self.assertEqual(termination["kind"], "terminate_instance")
        self.assertNotEqual(termination["kind"], "provision_instance")
        self.fixture.core.command_result(
            "rig-terminate-race",
            termination["id"],
            success=True,
            result={"mining_recovered": True, "latencies_s": {}},
            error=None,
        )
        self.assertEqual(
            self.fixture.core.scheduler.get_instance(created["id"])[
                "status"
            ],
            "TERMINATED",
        )
        self.assert_allocation_invariants(self.fixture)

    def test_control_plane_restart_preserves_active_ownership(self) -> None:
        self.fixture.add_host("rig-control-restart", "fafa0003", 2)
        created = self.fixture.core.scheduler.create_instance(
            request_payload("restart-control")
        )
        self.fixture.complete(
            "rig-control-restart",
            "prepare_gpus",
            {"prepared_at": utc_now(), "latencies_s": {}},
        )
        self.fixture.complete(
            "rig-control-restart",
            "provision_instance",
            {
                "ready_at": utc_now(),
                "ssh_host": "100.64.0.3",
                "ssh_port": created["ssh"]["port"],
                "container_name": "coresome-instance-restart",
                "latencies_s": {},
            },
        )
        restarted = Orchestrator(
            Database(
                Path(self.fixture.temporary.name) / "control.db",
                MIGRATIONS,
            ),
            self.fixture.config,
        )
        self.assertEqual(
            restarted.scheduler.get_instance(created["id"])["status"],
            "READY",
        )
        self.assertEqual(
            len(
                [
                    gpu
                    for gpu in restarted.overview()["gpus"]
                    if gpu["instance_id"] == created["id"]
                ]
            ),
            1,
        )
        restarted.maintenance_tick()
        with self.assertRaises(ConflictError):
            restarted.scheduler.create_instance(
                request_payload(
                    "duplicate-after-restart",
                    gpu_uuids=[created["gpus"][0]["gpu_uuid"]],
                )
            )
        self.assert_allocation_invariants(self.fixture)

    def test_network_partition_never_releases_claimed_gpu(self) -> None:
        self.fixture.add_host("rig-partition", "abab0004", 1)
        created = self.fixture.core.scheduler.create_instance(
            request_payload("partition")
        )
        self.fixture.complete(
            "rig-partition",
            "prepare_gpus",
            {"prepared_at": utc_now(), "latencies_s": {}},
        )
        connection = self.fixture.database.connect()
        try:
            connection.execute("BEGIN IMMEDIATE")
            connection.execute(
                "UPDATE hosts SET last_seen = ? WHERE host_id = ?",
                (utc_now() - 3600, "rig-partition"),
            )
            connection.execute("COMMIT")
        finally:
            connection.close()
        self.fixture.core.maintenance_tick()
        overview = self.fixture.core.overview()
        self.assertEqual(overview["hosts"][0]["status"], "OFFLINE")
        gpu = next(
            item
            for item in overview["gpus"]
            if item["uuid"] == created["gpus"][0]["gpu_uuid"]
        )
        self.assertEqual(gpu["state"], "PROVISIONING")
        self.assertEqual(gpu["instance_id"], created["id"])
        with self.assertRaises(ConflictError):
            self.fixture.core.scheduler.create_instance(
                request_payload(
                    "blocked-partition",
                    gpu_uuids=[gpu["uuid"]],
                )
            )
        self.assert_allocation_invariants(self.fixture)

    def test_stale_fence_and_command_cannot_mutate_terminal_allocation(self) -> None:
        self.fixture.add_host("rig-fence", "bcbc0005", 1)
        created = self.fixture.core.scheduler.create_instance(
            request_payload("fence")
        )
        prepare = self.fixture.core.claim_command("rig-fence")
        connection = self.fixture.database.connect()
        try:
            connection.execute("BEGIN IMMEDIATE")
            connection.execute(
                "UPDATE allocations SET fence_token = 'newer-fence' WHERE id = ?",
                (created["allocation_id"],),
            )
            connection.execute("COMMIT")
        finally:
            connection.close()
        with self.assertRaises(CoreError):
            self.fixture.core.command_result(
                "rig-fence",
                prepare["id"],
                success=True,
                result={},
                error=None,
            )

        self.fixture.core.request_terminate(created["id"])
        current = self.fixture.database.connect().execute(
            "SELECT id FROM commands WHERE allocation_id = ? AND kind = 'terminate_instance'",
            (created["allocation_id"],),
        ).fetchone()
        self.assertIsNotNone(current)

    def test_agent_rejects_stale_local_fence(self) -> None:
        root = Path(self.fixture.temporary.name)
        state = AgentState(root / "agent-state.json")
        state.put_allocation(
            "alloc-old",
            {
                "allocation_id": "alloc-old",
                "instance_id": "inst-aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee",
                "fence_token": "old-fence",
                "gpu_uuids": ["GPU-1111"],
                "desired_state": "PROVISIONING",
            },
        )
        manager = InstancesManager(
            {
                "tailscale_ip": "100.64.0.2",
                "instances_dir": str(root / "instances"),
            },
            state,
        )
        with self.assertRaises(WorkloadError):
            manager.prepare_gpus(
                {
                    "allocation_id": "alloc-old",
                    "instance_id": "inst-aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee",
                    "fence_token": "new-fence",
                    "gpu_uuids": ["GPU-1111"],
                }
            )

    def test_concurrent_allocation_and_termination_never_share_gpu(self) -> None:
        self.fixture.add_host("rig-alloc-term-race", "cdcd0006", 1)
        created = self.fixture.core.scheduler.create_instance(
            request_payload("owner")
        )
        gpu_uuid = created["gpus"][0]["gpu_uuid"]

        def terminate() -> str:
            return self.fixture.core.request_terminate(
                created["id"]
            )["status"]

        def allocate():
            return allocate_result(
                self.fixture,
                request_payload(
                    "contender",
                    gpu_uuids=[gpu_uuid],
                ),
            )

        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            term_future = pool.submit(terminate)
            alloc_future = pool.submit(allocate)
            term_status = term_future.result()
            allocation_result = alloc_future.result()
        self.assertEqual(term_status, "TERMINATING")
        self.assertEqual(allocation_result[0], "error")
        connection = self.fixture.database.connect()
        try:
            self.assertEqual(
                connection.execute(
                    "SELECT COUNT(*) FROM gpu_claims WHERE gpu_uuid = ?",
                    (gpu_uuid,),
                ).fetchone()[0],
                1,
            )
        finally:
            connection.close()
        self.assert_allocation_invariants(self.fixture)

    def test_unclaimed_reservation_expires_without_agent_interaction(self) -> None:
        self.fixture.add_host("rig-expire", "dede0007", 1)
        self.fixture.config["reservation_timeout_s"] = 1
        created = self.fixture.core.scheduler.create_instance(
            request_payload("expire")
        )
        connection = self.fixture.database.connect()
        try:
            connection.execute("BEGIN IMMEDIATE")
            connection.execute(
                """
                UPDATE allocations
                SET reservation_expires_at = ?
                WHERE id = ?
                """,
                (utc_now() - 1, created["allocation_id"]),
            )
            connection.execute("COMMIT")
        finally:
            connection.close()
        self.fixture.core.maintenance_tick()
        expired = self.fixture.core.scheduler.get_instance(created["id"])
        self.assertEqual(expired["status"], "FAILED")
        self.assertEqual(expired["status_reason"], "allocation_released")
        self.assertEqual(expired["billable_gpu_seconds"], 0)
        overview = self.fixture.core.overview()
        self.assertEqual(overview["gpus"][0]["state"], "MINING")
        commands = self.fixture.database.connect().execute(
            """
            SELECT state FROM commands
            WHERE allocation_id = ? AND kind = 'prepare_gpus'
            """,
            (created["allocation_id"],),
        ).fetchall()
        self.assertEqual([row["state"] for row in commands], ["cancelled"])
        self.assert_allocation_invariants(self.fixture)

    def test_inflight_expired_reservation_stays_fenced_until_cleanup(self) -> None:
        self.fixture.add_host("rig-expire-inflight", "efef0008", 1)
        self.fixture.config["reservation_timeout_s"] = 1
        created = self.fixture.core.scheduler.create_instance(
            request_payload("expire-inflight")
        )
        prepare = self.fixture.core.claim_command("rig-expire-inflight")
        connection = self.fixture.database.connect()
        try:
            connection.execute("BEGIN IMMEDIATE")
            connection.execute(
                "UPDATE allocations SET reservation_expires_at = ? WHERE id = ?",
                (utc_now() - 1, created["allocation_id"]),
            )
            connection.execute("COMMIT")
        finally:
            connection.close()
        self.fixture.core.maintenance_tick()
        failed = self.fixture.core.scheduler.get_instance(created["id"])
        self.assertEqual(failed["status"], "FAILED")
        with self.assertRaises(ConflictError):
            self.fixture.core.scheduler.create_instance(
                request_payload(
                    "blocked",
                    gpu_uuids=[created["gpus"][0]["gpu_uuid"]],
                )
            )
        self.fixture.core.command_result(
            "rig-expire-inflight",
            prepare["id"],
            success=True,
            result={"prepared_at": utc_now(), "latencies_s": {}},
            error=None,
        )
        cleanup = self.fixture.core.claim_command(
            "rig-expire-inflight"
        )
        self.assertEqual(cleanup["kind"], "cleanup_allocation")
        self.fixture.core.command_result(
            "rig-expire-inflight",
            cleanup["id"],
            success=True,
            result={"mining_recovered": True, "latencies_s": {}},
            error=None,
        )
        self.assertEqual(
            self.fixture.core.overview()["gpus"][0]["state"], "MINING"
        )
        self.assert_allocation_invariants(self.fixture)

    def test_provisioning_timeout_keeps_claim_until_cleanup(self) -> None:
        self.fixture.add_host("rig-provision-timeout", "f1f1f1f1", 2)
        created = self.fixture.core.scheduler.create_instance(
            request_payload("timeout")
        )
        self.fixture.complete(
            "rig-provision-timeout",
            "prepare_gpus",
            {"prepared_at": utc_now(), "latencies_s": {}},
        )
        self.fixture.core.claim_command("rig-provision-timeout")
        connection = self.fixture.database.connect()
        try:
            connection.execute("BEGIN IMMEDIATE")
            connection.execute(
                """
                UPDATE allocations SET provisioning_deadline_at = ?
                WHERE id = ?
                """,
                (utc_now() - 1, created["allocation_id"]),
            )
            connection.execute("COMMIT")
        finally:
            connection.close()
        self.fixture.core.maintenance_tick()
        timed_out = self.fixture.core.scheduler.get_instance(created["id"])
        self.assertEqual(timed_out["status"], "FAILED")
        self.assertEqual(timed_out["billable_gpu_seconds"], 0)
        second = self.fixture.core.scheduler.create_instance(
            request_payload("after-timeout")
        )
        self.assertNotEqual(
            second["ssh"]["port"], created["ssh"]["port"]
        )
        self.assertEqual(
            self.fixture.core.claim_command("rig-provision-timeout")[
                "kind"
            ],
            "cleanup_allocation",
        )
        self.assert_allocation_invariants(self.fixture)

    def test_unknown_agent_claim_is_quarantined_and_cleaned(self) -> None:
        self.fixture.add_host("rig-orphan", "a2a2a2a2", 1)
        self.fixture.config["orphan_claim_grace_s"] = 0
        gpu_uuid = self.fixture.core.overview()["gpus"][0]["uuid"]
        heartbeat = {
            "hostname": "rig-orphan",
            "agent_version": "test",
            "cpu_model": "test-cpu",
            "cpu_threads": 48,
            "memory_total_mb": 128000,
            "disk_total_gb": 2000,
            "disk_free_gb": 1800,
            "network": {"tailscale_ip": "100.64.0.1"},
            "instances": [],
            "local_claims": [
                {
                    "allocation_id": "alloc-orphaned",
                    "instance_id": "inst-orphaned",
                    "gpu_uuids": [gpu_uuid],
                    "desired_state": "RUNNING",
                    "ssh_port": 22000,
                }
            ],
            "gpus": [
                {
                    "uuid": gpu_uuid,
                    "alias": "01",
                    "pci_bus_id": "0000:01:00.0",
                    "model": "Test GPU",
                    "vram_mb": 16000,
                    "health": {"status": "ok"},
                    "mining_enabled": False,
                    "mining_active": False,
                }
            ],
        }
        self.fixture.core.heartbeat("rig-orphan", heartbeat)
        overview = self.fixture.core.overview()
        self.assertTrue(overview["gpus"][0]["orphaned_local_claim"])
        self.assertEqual(overview["gpus"][0]["state"], "MAINTENANCE")
        with self.assertRaises(NoCapacityError):
            self.fixture.core.scheduler.create_instance(
                request_payload("cannot-use-orphan")
            )
        self.fixture.core.maintenance_tick()
        cleanup = self.fixture.core.claim_command("rig-orphan")
        self.assertEqual(cleanup["kind"], "cleanup_allocation")
        self.assertEqual(cleanup["allocation_id"], "alloc-orphaned")
        self.fixture.core.command_result(
            "rig-orphan",
            cleanup["id"],
            success=True,
            result={"mining_recovered": True, "latencies_s": {}},
            error=None,
        )
        heartbeat["local_claims"] = []
        heartbeat["gpus"][0]["mining_active"] = True
        self.fixture.core.heartbeat("rig-orphan", heartbeat)
        gpu = self.fixture.core.overview()["gpus"][0]
        self.assertFalse(gpu["orphaned_local_claim"])
        self.assertEqual(gpu["state"], "MINING")

    def test_previous_mining_intent_survives_allocation_release(self) -> None:
        self.fixture.add_host("rig-no-mining", "b3b3b3b3", 1, mining=False)
        created = self.fixture.core.scheduler.create_instance(
            request_payload("preserve-intent")
        )
        self.fixture.complete(
            "rig-no-mining",
            "prepare_gpus",
            {"prepared_at": utc_now(), "latencies_s": {}},
        )
        self.fixture.complete(
            "rig-no-mining",
            "provision_instance",
            {
                "ready_at": utc_now(),
                "ssh_host": "100.64.0.1",
                "ssh_port": created["ssh"]["port"],
                "container_name": "coresome-instance-intent",
                "latencies_s": {},
            },
        )
        self.fixture.core.request_terminate(created["id"])
        termination = self.fixture.core.claim_command(
            "rig-no-mining"
        )
        gpu_uuid = created["gpus"][0]["gpu_uuid"]
        self.fixture.core.command_result(
            "rig-no-mining",
            termination["id"],
            success=True,
            result={
                "mining_recovered": True,
                "mining_started_by_gpu": {gpu_uuid: False},
                "latencies_s": {},
            },
            error=None,
        )
        gpu = self.fixture.core.overview()["gpus"][0]
        self.assertEqual(gpu["state"], "AVAILABLE")
        connection = self.fixture.database.connect()
        try:
            self.assertEqual(
                connection.execute(
                    "SELECT desired_mining FROM gpus WHERE gpu_uuid = ?",
                    (gpu_uuid,),
                ).fetchone()[0],
                0,
            )
        finally:
            connection.close()

    def test_agent_restart_preserves_running_workload(self) -> None:
        root = Path(self.fixture.temporary.name)
        state = AgentState(root / "agent-state.json")
        state.put_allocation(
            "alloc-restart",
            {
                "allocation_id": "alloc-restart",
                "instance_id": "inst-aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee",
                "fence_token": "fence",
                "gpu_uuids": ["GPU-restart"],
                "desired_state": "RUNNING",
                "container_name": "coresome-instance-restart",
                "ssh_port": 22000,
                "prepared": True,
            },
        )
        reloaded = AgentState(root / "agent-state.json")
        manager = InstancesManager(
            {
                "tailscale_ip": "100.64.0.2",
                "instances_dir": str(root / "instances"),
                "container_egress_policy_enabled": False,
                "instance_rate_limit_enabled": False,
            },
            reloaded,
        )
        calls: list[list[str]] = []

        def fake_cmd(args: list[str], **_: object):
            calls.append(args)

            class Result:
                stdout = "enabled\n"
                returncode = 0
                stderr = ""

            return Result()

        def fake_inspect(name: str):
            if name.startswith("coresome-pearl-"):
                return {"Id": name}
            return {"State": {"Running": True}}

        manager._cmd = fake_cmd  # type: ignore[method-assign]
        manager._inspect_container = fake_inspect  # type: ignore[method-assign]
        manager._wait_ssh = lambda port, timeout=None: 0.01  # type: ignore[method-assign]
        # No test may consult the controller on the physical test runner.
        with mock.patch("coresome.thermal_host.ENABLED", root / "thermal-enabled") as marker:
            report = manager.reconcile_local()
            self.assertEqual(report["running"], ["alloc-restart"])
            marker.touch()
            with mock.patch("coresome.thermal_host.snapshot", return_value={}):
                self.assertEqual(manager.reconcile_local()["running"], [])
            managed = {"GPU-restart": {"status": "protecting", "isolate": False, "blocked": True}}
            with mock.patch("coresome.thermal_host.snapshot", return_value=managed):
                self.assertEqual(manager.reconcile_local()["running"], ["alloc-restart"])
                managed["GPU-restart"]["isolate"] = True
                self.assertEqual(manager.reconcile_local()["running"], [])
        self.assertTrue(
            any(
                call[:2] == [manager.miner_cli, "stop"]
                and call[2] == "GPU-restart"
                for call in calls
            )
        )
        self.assertFalse(
            any(call[:2] == [manager.docker, "start"] for call in calls)
        )

    def test_mining_enforcement_disables_rented_gpu_unit(self) -> None:
        root = Path(self.fixture.temporary.name)
        state = AgentState(root / "agent-state.json")
        state.put_allocation(
            "alloc-rented",
            {
                "allocation_id": "alloc-rented",
                "instance_id": "inst-aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee",
                "fence_token": "fence",
                "gpu_uuids": ["GPU-1111"],
                "desired_state": "RUNNING",
            },
        )
        manager = InstancesManager(
            {
                "tailscale_ip": "100.64.0.2",
                "instances_dir": str(root / "instances"),
            },
            state,
        )
        calls: list[list[str]] = []

        def fake_cmd(args: list[str], **_: object):
            calls.append(args)

            class Result:
                returncode = 0
                stderr = ""
                stdout = (
                    "enabled\n"
                    if args[:2] == ["systemctl", "is-enabled"]
                    else ""
                )

            return Result()

        manager._cmd = fake_cmd  # type: ignore[method-assign]
        manager._inspect_container = lambda _: None  # type: ignore[method-assign]
        manager.ensure_miners_disabled_for_claims()
        self.assertIn(
            [manager.miner_cli, "stop", "GPU-1111"], calls
        )
        self.assertIn(
            [
                "systemctl",
                "mask",
                "--runtime",
                "coresome-miner@GPU-1111.service",
            ],
            calls,
        )


if __name__ == "__main__":
    unittest.main()
