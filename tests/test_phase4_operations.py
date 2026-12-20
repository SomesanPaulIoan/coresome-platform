from __future__ import annotations

import json
import threading
import unittest
import urllib.error
import urllib.request

from commercial.service import ServiceError
from coresome.control_plane import AdminHandler, CoresomeHTTPServer
from coresome.core import CoreError
from coresome.scheduler import NoCapacityError
from tests.test_commercial_platform import CommercialFixture
from tests.test_phase1_core import CoreFixture, SSH_KEY


class Phase4OperationsStateTests(unittest.TestCase):
    def setUp(self) -> None:
        self.fixture = CoreFixture()

    def tearDown(self) -> None:
        self.fixture.close()

    def request(self, **overrides):
        payload = {
            "name": "operations-test",
            "image": "coresome/cuda-ubuntu:phase1",
            "gpu_count": 1,
            "vcpus": 4,
            "memory_mb": 8192,
            "disk_gb": 40,
            "ssh_public_key": SSH_KEY,
            "env": {},
        }
        payload.update(overrides)
        return self.fixture.core.scheduler.create_instance(payload)

    def test_host_drain_blocks_new_allocations_and_survives_heartbeat(self) -> None:
        self.fixture.add_host("rig-fence", "33333333", 1)
        result = self.fixture.core.set_host_operator_state(
            "rig-fence", "DRAINING", "planned maintenance window", actor="test"
        )
        self.assertFalse(result["scheduling_enabled"])
        with self.assertRaises(NoCapacityError):
            self.request()

        # A heartbeat updates connectivity, not the operator scheduling fence.
        self.fixture.add_host("rig-fence", "33333333", 1)
        host = self.fixture.core.overview()["hosts"][0]
        self.assertEqual(host["operator_state"], "DRAINING")
        self.assertFalse(host["scheduling_enabled"])
        with self.assertRaises(NoCapacityError):
            self.request()

        self.fixture.core.set_host_operator_state(
            "rig-fence", "NORMAL", "maintenance complete", actor="test"
        )
        created = self.request()
        self.assertEqual(created["status"], "PROVISIONING")

    def test_gpu_quarantine_preserves_active_claim_and_requalification_requires_evidence(self) -> None:
        uuids = self.fixture.add_host("rig-gpu-fence", "44444444", 1)
        created = self.request()
        gpu_uuid = uuids[0]
        claimed = next(
            gpu
            for gpu in self.fixture.core.overview()["gpus"]
            if gpu["instance_id"] == created["id"]
        )
        self.assertEqual(claimed["uuid"], gpu_uuid)

        result = self.fixture.core.set_gpu_operator_state(
            gpu_uuid,
            "quarantine",
            "Xid investigation",
            actor="test",
        )
        self.assertTrue(result["operator_quarantine"])
        self.assertTrue(result["active_claim_preserved"])
        self.assertEqual(
            self.fixture.core.scheduler.get_instance(created["id"])["status"],
            "PROVISIONING",
        )

        with self.assertRaises(CoreError):
            self.fixture.core.set_gpu_operator_state(
                gpu_uuid,
                "requalify",
                "requalified",
                actor="test",
                evidence="",
            )
        # Release the fixture claim through the normal lifecycle before restoring.
        connection = self.fixture.database.connect()
        try:
            with self.fixture.database.transaction(connection):
                connection.execute(
                    "DELETE FROM gpu_claims WHERE gpu_uuid = ?", (gpu_uuid,)
                )
        finally:
            connection.close()
        restored = self.fixture.core.set_gpu_operator_state(
            gpu_uuid,
            "requalify",
            "qualification checks passed",
            actor="test",
            evidence="docs/evidence/qualification.json",
        )
        self.assertFalse(restored["operator_quarantine"])
        gpu = self.fixture.core.overview()["gpus"][0]
        self.assertTrue(gpu["commercial_qualified"])
        self.assertEqual(gpu["sanitization_status"], "qualified_unsanitized")

    def test_launch_gate_can_require_measured_sanitization(self) -> None:
        self.fixture.config["require_gpu_sanitization"] = True
        uuids = self.fixture.add_host("rig-sanitize", "55555555", 1)
        with self.assertRaises(NoCapacityError):
            self.request()
        self.fixture.core.set_gpu_operator_state(
            uuids[0],
            "requalify",
            "bench and sanitization matrix completed",
            actor="test",
            sanitization_status="sanitization_verified",
            evidence="docs/GPU_SANITIZATION_MATRIX.md#rig-1",
        )
        created = self.request()
        claimed = next(
            gpu
            for gpu in self.fixture.core.overview()["gpus"]
            if gpu["instance_id"] == created["id"]
        )
        self.assertEqual(claimed["uuid"], uuids[0])


class Phase4OperationsAdminTests(unittest.TestCase):
    def setUp(self) -> None:
        self.f = CommercialFixture()

    def tearDown(self) -> None:
        self.f.close()

    def test_host_and_gpu_actions_require_admin_confirmation_and_audit(self) -> None:
        with self.assertRaises(ServiceError) as forbidden:
            self.f.service.admin_set_host_state(
                self.f.customer_auth,
                "rig2",
                {
                    "state": "DRAINING",
                    "reason": "customer cannot do this",
                    "confirm_host_id": "rig2",
                },
            )
        self.assertEqual(forbidden.exception.code, "ADMIN_REQUIRED")
        with self.assertRaises(ServiceError) as confirmation:
            self.f.service.admin_set_host_state(
                self.f.admin_auth,
                "rig2",
                {
                    "state": "DRAINING",
                    "reason": "maintenance window",
                    "confirm_host_id": "wrong",
                },
            )
        self.assertEqual(confirmation.exception.code, "CONFIRMATION_REQUIRED")
        result = self.f.service.admin_set_host_state(
            self.f.admin_auth,
            "rig2",
            {
                "state": "DRAINING",
                "reason": "maintenance window",
                "confirm_host_id": "rig2",
            },
        )
        self.assertEqual(result["operator_state"], "DRAINING")
        gpu = self.f.service.admin_set_gpu_operator_state(
            self.f.admin_auth,
            "GPU-fake-4090-5",
            {
                "action": "quarantine",
                "reason": "temperature investigation",
                "confirm_gpu_uuid": "GPU-fake-4090-5",
                "sanitization_status": "qualified_unsanitized",
                "evidence": "",
            },
        )
        self.assertTrue(gpu["operator_quarantine"])
        connection = self.f.service._connection()
        try:
            actions = {
                row["action"]
                for row in connection.execute(
                    "SELECT action FROM audit_events WHERE action LIKE 'admin.%state%'"
                ).fetchall()
            }
        finally:
            connection.close()
        self.assertIn("admin.host_state_changed", actions)
        self.assertIn("admin.gpu_operator_state_changed", actions)

    def test_control_plane_operation_routes_accept_only_admin_or_commercial(self) -> None:
        calls: list[tuple] = []

        class FakeCore:
            def set_host_operator_state(self, host_id, state, reason, *, actor):
                calls.append(("host", host_id, state, reason, actor))
                return {"host_id": host_id, "operator_state": state}

            def set_gpu_operator_state(self, gpu_uuid, action, reason, **kwargs):
                calls.append(("gpu", gpu_uuid, action, reason, kwargs))
                return {"gpu_uuid": gpu_uuid, "action": action}

        server = CoresomeHTTPServer(
            ("127.0.0.1", 0),
            AdminHandler,
            {
                "config": {"max_connections": 4, "listen_backlog": 16},
                "core": FakeCore(),
                "admin_token": "a" * 40,
                "commercial_token": "c" * 40,
                "model_cache_token": "m" * 40,
            },
        )
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        base = f"http://127.0.0.1:{server.server_address[1]}"
        try:
            request = urllib.request.Request(
                base + "/api/v1/hosts/rig2/operator-state",
                data=json.dumps(
                    {"state": "DRAINING", "reason": "maintenance window"}
                ).encode("utf-8"),
                headers={
                    "Authorization": "Bearer " + "c" * 40,
                    "Content-Type": "application/json",
                },
                method="POST",
            )
            with urllib.request.urlopen(request, timeout=3) as response:
                self.assertEqual(response.status, 200)
            self.assertEqual(calls[0][-1], "commercial:operations")

            denied = urllib.request.Request(
                base + "/api/v1/gpus/GPU-test/operator-state",
                data=json.dumps(
                    {
                        "action": "quarantine",
                        "reason": "temperature investigation",
                    }
                ).encode("utf-8"),
                headers={
                    "Authorization": "Bearer " + "m" * 40,
                    "Content-Type": "application/json",
                },
                method="POST",
            )
            with self.assertRaises(urllib.error.HTTPError) as error:
                urllib.request.urlopen(denied, timeout=3)
            self.assertEqual(error.exception.code, 403)
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=3)


if __name__ == "__main__":
    unittest.main()
