from __future__ import annotations

import json
import tempfile
import time
import unittest
import uuid
from pathlib import Path

from commercial.infra import InfraError
from commercial.security import token_hash
from commercial.service import CommercialService, ServiceError


ROOT = Path(__file__).resolve().parents[1]
SSH_KEY = (
    "ssh-ed25519 "
    "dGVzdC1rZXktYmxvYg== "
    "test@coresome"
)
MODEL = "NVIDIA GeForce RTX 4090"


class FakeInfra:
    def __init__(self) -> None:
        self.instances: dict[str, dict] = {}
        self.intervals: list[dict] = []
        self.calls: list[tuple] = []
        self.by_idempotency: dict[str, str] = {}
        self.create_error: InfraError | None = None
        gpus = []
        for index in range(1, 6):
            gpus.append(
                {
                    "uuid": f"GPU-fake-4090-{index}",
                    "host_id": "rig2",
                    "host_name": "rig2",
                    "alias": str(index),
                    "pci_bus_id": f"0000:0{index}:00.0",
                    "model": MODEL,
                    "vram_mb": 24564,
                    "vram_used_mb": 512 if index == 1 else 1,
                    "gpu_utilization_percent": 37 if index == 1 else 0,
                    "state": "RENTED" if index == 1 else "MINING",
                    "commercial_qualified": index != 5,
                    "qualification_reason": (
                        "excluded for test" if index == 5 else None
                    ),
                    "health_status": "ok",
                    "health_detail": "",
                    "hashrate_hs": 1,
                    "temperature_c": 65,
                    "power_draw_w": 280,
                    "power_limit_w": 320,
                    "pcie": {
                        "gen_current": 4,
                        "gen_max": 4,
                        "width_current": 16,
                        "width_max": 16,
                    },
                    "topology": {},
                    "accepted_shares": 1,
                    "rejected_shares": 0,
                    "instance_id": "infra-existing" if index == 1 else None,
                    "orphaned_local_claim": False,
                }
            )
        self.overview_data = {
            "summary": {
                "hosts_total": 1,
                "hosts_online": 1,
                "gpus_total": 5,
                "gpus_available": 3,
                "gpus_mining": 4,
                "gpus_rented": 1,
                "instances_active": 1,
            },
            "hosts": [
                {
                    "host_id": "rig2",
                    "name": "Rig 2",
                    "hostname": "private-host",
                    "location": "private",
                    "status": "ONLINE",
                    "agent_version": "test",
                    "last_seen": "2026-12-17T18:00:00Z",
                    "cpu_model": "AMD EPYC",
                    "cpu_threads": 48,
                    "memory_total_mb": 128000,
                    "memory_available_mb": 110000,
                    "usable_vcpus": 40,
                    "usable_memory_mb": 110000,
                    "disk_free_gb": 1600,
                    "storage": {
                        "remaining_uncommitted_bytes": 1500 * 1024**3,
                        "customer_reserved_bytes": 0,
                    },
                }
            ],
            "gpus": gpus,
            "available_groups": [],
            "instances": [
                {
                    "id": "infra-existing",
                    "host_id": "rig2",
                    "status": "READY",
                    "vcpus": 4,
                    "memory_mb": 8192,
                    "disk_gb": 20,
                    "storage_bytes": 20 * 1024**3,
                    "gpus": [],
                }
            ],
            "events": [],
            "generated_at": "2026-12-17T18:00:00Z",
        }

    def overview(self) -> dict:
        self.calls.append(("overview",))
        return json.loads(json.dumps(self.overview_data))

    def operations_status(self) -> dict:
        return {
            "controller": {"state": "running", "database_integrity": "ok"},
            "backup": {"integrity": "ok"},
            "monitor": {"ok": True},
        }

    def create_instance(self, payload: dict, idempotency_key: str) -> dict:
        self.calls.append(("create", payload, idempotency_key))
        if self.create_error:
            raise self.create_error
        if idempotency_key in self.by_idempotency:
            return self.instance(self.by_idempotency[idempotency_key])
        instance_id = "inst-" + str(uuid.uuid4())
        gpu_uuids = payload.get("gpu_uuids") or [
            f"GPU-fake-4090-{index}"
            for index in range(2, 2 + int(payload["gpu_count"]))
        ]
        models = {
            uuid: MODEL
            for uuid in gpu_uuids
        }
        self.instances[instance_id] = {
            "id": instance_id,
            "allocation_id": "alloc-" + instance_id,
            "owner": payload["owner"],
            "name": payload["name"],
            "host_id": payload["preferred_host"],
            "image": payload["image"],
            "gpu_count": payload["gpu_count"],
            "gpus": [
                {
                    "gpu_uuid": uuid,
                    "host_id": payload["preferred_host"],
                    "model": models[uuid],
                    "vram_mb": 24564,
                    "topology": {},
                }
                for uuid in gpu_uuids
            ],
            "vcpus": payload["vcpus"],
            "memory_mb": payload["memory_mb"],
            "disk_gb": payload["storage_gb"],
            "storage_bytes": payload["storage_gb"] * 1024**3,
            "status": "PROVISIONING",
            "status_reason": "waiting_for_gpu_release",
            "ssh": {"host": None, "port": 22001, "user": "root", "command": None},
            "created_at": "2026-12-17T18:01:00Z",
            "ready_at": None,
            "terminated_at": None,
            "billable_gpu_seconds": 0,
        }
        self.by_idempotency[idempotency_key] = instance_id
        return self.instance(instance_id)

    def instance(self, instance_id: str) -> dict:
        if instance_id not in self.instances:
            raise InfraError(404, "unknown instance")
        return json.loads(json.dumps(self.instances[instance_id]))

    def transition(self, instance_id: str, action: str) -> dict:
        self.calls.append(("transition", instance_id, action))
        instance = self.instances[instance_id]
        accepted = {
            "stop": "STOPPING",
            "start": "STARTING",
            "terminate": "TERMINATING",
        }[action]
        instance["status"] = accepted
        return {"status": accepted, "status_reason": action + "_requested"}

    def usage(self) -> dict:
        return {"intervals": json.loads(json.dumps(self.intervals))}

    def metrics(self, instance_id: str) -> dict:
        return {
            "instance_id": instance_id,
            "metrics": [
                {
                    "collected_at": 1000.0,
                    "container_state": "running",
                    "running": 1,
                    "cpu_percent": 20,
                    "memory_mb": 1024,
                    "storage_used_bytes": 2 * 1024**3,
                    "pids": 5,
                    "detail": {
                        "network_rx_bytes": 1000,
                        "network_tx_bytes": 500,
                    },
                },
                {
                    "collected_at": 1015.0,
                    "container_state": "running",
                    "running": 1,
                    "cpu_percent": 25,
                    "memory_mb": 1100,
                    "storage_used_bytes": 2 * 1024**3,
                    "pids": 6,
                    "detail": {
                        "network_rx_bytes": 2000,
                        "network_tx_bytes": 1000,
                    },
                },
            ],
        }

    def logs(self, instance_id: str, tail: int = 200) -> dict:
        return {"logs": "bounded customer log output"}

    def make_ready(self, instance_id: str, gpu_seconds: float = 3600) -> None:
        instance = self.instances[instance_id]
        instance["status"] = "READY"
        instance["status_reason"] = "ready"
        instance["ready_at"] = "2026-12-17T18:05:00Z"
        instance["ssh"] = {
            "host": "100.106.202.56",
            "port": 22001,
            "user": "root",
            "command": "ssh -p 22001 -i <private-key-file> root@100.106.202.56",
        }
        instance["billable_gpu_seconds"] = gpu_seconds
        started = time.time() - gpu_seconds / max(1, instance["gpu_count"])
        self.intervals = [
            {
                "id": "use-1",
                "instance_id": instance_id,
                "started_at": started,
                "stopped_at": None,
                "billable_seconds": gpu_seconds / instance["gpu_count"],
                "billable_gpu_seconds": gpu_seconds,
                "gpu_count": instance["gpu_count"],
                "gpu_models": [MODEL] * instance["gpu_count"],
                "vcpus": instance["vcpus"],
                "memory_mb": instance["memory_mb"],
                "disk_gb": instance["disk_gb"],
                "storage_bytes": instance["storage_bytes"],
                "reason": None,
            }
        ]


class CommercialFixture:
    def __init__(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.infra = FakeInfra()
        root = Path(self.temp.name)
        self.config = {
            "database": str(root / "commercial.db"),
            "migrations_dir": str(ROOT / "commercial" / "migrations"),
            "static_dir": str(root / "static"),
            "infra": {"base_url": "https://x", "ca_cert": "x", "token_file": "x"},
            "bind": "127.0.0.3",
            "port": 29480,
            "public_origin": "https://100.119.169.43:8443",
            "registration_mode": "invite",
            "cookie_secure": True,
            "login_max_attempts": 5,
            "login_window_s": 900,
            "login_lockout_s": 900,
            "balance_enforcement": True,
            "location_labels": {"rig2": "EU West · Site B"},
            "launch_blockers": ["test blocker"],
        }
        self.service = CommercialService(self.config, infra=self.infra)
        self.admin = self.service.create_user_direct(
            email="owner@coresome.test",
            display_name="Owner",
            password="Owner-Test-Password-42!",
            role="admin",
            status="APPROVED",
            email_verified=True,
        )
        self.customer = self.service.create_user_direct(
            email="customer-a@coresome.test",
            display_name="Customer A",
            password="Customer-A-Password-42!",
            role="customer",
            status="APPROVED",
            email_verified=True,
        )
        self.other = self.service.create_user_direct(
            email="customer-b@coresome.test",
            display_name="Customer B",
            password="Customer-B-Password-42!",
            role="customer",
            status="APPROVED",
            email_verified=True,
        )
        self.admin_auth = self._auth("owner@coresome.test", "Owner-Test-Password-42!")
        self.customer_auth = self._auth(
            "customer-a@coresome.test", "Customer-A-Password-42!"
        )
        self.other_auth = self._auth(
            "customer-b@coresome.test", "Customer-B-Password-42!"
        )
        self._topup(self.customer_auth, 50)
        self._topup(self.other_auth, 50)

    def _auth(self, email: str, password: str) -> dict:
        login = self.service.login({"email": email, "password": password})
        auth = self.service.authenticate(login["session_token"])
        assert auth is not None
        return auth

    def _topup(self, auth: dict, amount: int) -> None:
        self.service.topup_test_credit(auth, {"amount_usd": amount})

    def close(self) -> None:
        self.temp.cleanup()


class CommercialPlatformTests(unittest.TestCase):
    def setUp(self) -> None:
        self.f = CommercialFixture()

    def tearDown(self) -> None:
        self.f.close()

    def _offer(self) -> dict:
        return self.f.service.public_offers({"min_gpus": "3"})["offers"][0]

    def _add_key(self, auth: dict) -> dict:
        return self.f.service.add_ssh_key(
            auth, {"name": "laptop", "public_key": SSH_KEY}
        )

    def _deploy(self, auth: dict, offer: dict, key: dict, **overrides) -> dict:
        payload = {
            "name": "commercial-test",
            "offer_id": offer["id"],
            "template_id": "pytorch-cuda",
            "gpu_count": 1,
            "vcpus": 4,
            "memory_mb": 8192,
            "storage_gb": 20,
            "ssh_key_id": key["id"],
            "env": {"EXP": "test"},
        }
        payload.update(overrides)
        return self.f.service.deploy_instance(
            auth,
            payload,
            idempotency_key="deploy-" + str(uuid.uuid4()),
        )

    def test_public_offers_are_scheduler_backed_and_do_not_expose_host_ids(self) -> None:
        overview = self.f.service.public_offers()
        offer = overview["offers"][0]
        self.assertEqual(offer["model"], MODEL)
        self.assertEqual(offer["available_count"], 3)
        self.assertEqual(offer["hardware_qualified_count"], 4)
        self.assertEqual(offer["internal_only_count"], 1)
        self.assertEqual(offer["supported_gpu_counts"], [1, 2, 3, 4])
        self.assertNotIn("host_id", json.dumps(offer))
        self.assertNotIn("GPU-fake", json.dumps(offer))

    def test_invite_registration_stays_pending_until_operator_approval(self) -> None:
        invite = self.f.service.admin_create_invite(
            self.f.admin_auth,
            {"email": "pending@coresome.test", "ttl_hours": 2},
        )["invite_code"]
        accepted = self.f.service.register(
            {
                "email": "pending@coresome.test",
                "display_name": "Pending User",
                "password": "Pending-User-Password-42!",
                "invite_code": invite,
            }
        )
        self.assertTrue(accepted["accepted"])
        auth = self.f._auth(
            "pending@coresome.test", "Pending-User-Password-42!"
        )
        self.assertFalse(auth["user"]["can_deploy"])
        key = self._add_key(auth)
        offer = self._offer()
        with self.assertRaises(ServiceError) as raised:
            self._deploy(auth, offer, key)
        self.assertEqual(raised.exception.code, "APPROVAL_REQUIRED")

    def test_deploy_is_idempotent_and_cross_account_access_is_hidden(self) -> None:
        key_a = self._add_key(self.f.customer_auth)
        key_b = self._add_key(self.f.other_auth)
        offer = self._offer()
        payload = {
            "name": "owned-instance",
            "offer_id": offer["id"],
            "template_id": "pytorch-cuda",
            "gpu_count": 1,
            "vcpus": 4,
            "memory_mb": 8192,
            "storage_gb": 20,
            "ssh_key_id": key_a["id"],
        }
        first = self.f.service.deploy_instance(
            self.f.customer_auth,
            payload,
            idempotency_key="same-request-key",
        )
        second = self.f.service.deploy_instance(
            self.f.customer_auth,
            payload,
            idempotency_key="same-request-key",
        )
        self.assertEqual(first["id"], second["id"])
        create_calls = [
            call for call in self.f.infra.calls if call[0] == "create"
        ]
        self.assertEqual(len(create_calls), 1)
        self.assertTrue(
            create_calls[0][1]["owner"].startswith("customer:")
        )
        with self.assertRaises(ServiceError) as raised:
            self.f.service.instance_detail(
                self.f.other_auth, first["id"]
            )
        self.assertEqual(raised.exception.status, 404)
        with self.assertRaises(ServiceError) as raised:
            self.f.service.stop_instance(
                self.f.other_auth, first["id"]
            )
        self.assertEqual(raised.exception.status, 404)

    def test_resource_limits_balance_and_template_validation_are_server_side(self) -> None:
        key = self._add_key(self.f.customer_auth)
        offer = self._offer()
        with self.assertRaises(ServiceError) as raised:
            self._deploy(
                self.f.customer_auth,
                offer,
                key,
                template_id="comfyui",
            )
        self.assertEqual(raised.exception.code, "TEMPLATE_UNAVAILABLE")
        with self.assertRaises(ServiceError) as raised:
            self._deploy(
                self.f.customer_auth,
                offer,
                key,
                vcpus=999,
            )
        self.assertEqual(raised.exception.code, "INVALID_INPUT")
        with self.assertRaises(ServiceError) as raised:
            self._deploy(
                self.f.customer_auth,
                offer,
                key,
                memory_mb=90000,
            )
        self.assertEqual(raised.exception.code, "RESOURCE_LIMIT_CHANGED")
        self.assertNotIn(
            "create", [call[0] for call in self.f.infra.calls]
        )

    def test_ready_usage_creates_authoritative_simulated_charge(self) -> None:
        key = self._add_key(self.f.customer_auth)
        offer = self._offer()
        deployed = self._deploy(self.f.customer_auth, offer, key)
        infra_id = next(iter(self.f.infra.instances))
        self.f.infra.make_ready(infra_id, gpu_seconds=3600)
        detail = self.f.service.instance_detail(
            self.f.customer_auth, deployed["id"]
        )
        self.assertEqual(detail["status"], "READY")
        self.assertIsNotNone(detail["ssh"])
        summary = self.f.service.billing_summary(self.f.customer_auth)
        self.assertEqual(len(summary["usage"]), 1)
        self.assertGreater(summary["usage"][0]["cost_usd"], 0.35)
        self.assertEqual(summary["balance_usd"], 50)
        self.assertLess(summary["available_after_open_usage_usd"], 50)
        # The interval is still open, so it is estimated but not finalized.
        self.assertNotIn(
            "USAGE",
            [item["kind"] for item in summary["transactions"]],
        )

    def test_stop_restart_terminate_and_balance_enforcement(self) -> None:
        key = self._add_key(self.f.customer_auth)
        offer = self._offer()
        deployed = self._deploy(self.f.customer_auth, offer, key)
        infra_id = next(iter(self.f.infra.instances))
        self.f.infra.make_ready(infra_id, gpu_seconds=10)
        with self.assertRaises(ServiceError) as raised:
            self.f.service.terminate_instance(
                self.f.customer_auth,
                deployed["id"],
                acknowledge_data_loss=False,
            )
        self.assertEqual(
            raised.exception.code, "DATA_LOSS_ACKNOWLEDGEMENT_REQUIRED"
        )
        restart = self.f.service.restart_instance(
            self.f.customer_auth, deployed["id"]
        )
        self.assertEqual(restart["restart"]["state"], "WAITING_STOP")
        self.f.infra.instances[infra_id]["status"] = "STOPPED"
        self.f.infra.overview_data["instances"] = [
            {
                "id": infra_id,
                "host_id": "rig2",
                "status": "STOPPED",
                "vcpus": 4,
                "memory_mb": 8192,
                "disk_gb": 20,
                "storage_bytes": 20 * 1024**3,
                "gpus": [],
            }
        ]
        self.f.service.background_tick()
        self.assertEqual(
            self.f.infra.instances[infra_id]["status"], "STARTING"
        )
        terminated = self.f.service.terminate_instance(
            self.f.customer_auth,
            deployed["id"],
            acknowledge_data_loss=True,
        )
        self.assertEqual(terminated["status"], "TERMINATING")

    def test_metrics_are_scoped_to_owned_deployment(self) -> None:
        key = self._add_key(self.f.customer_auth)
        offer = self._offer()
        deployed = self._deploy(self.f.customer_auth, offer, key)
        infra_id = next(iter(self.f.infra.instances))
        self.f.infra.make_ready(infra_id)
        metrics = self.f.service.instance_metrics(
            self.f.customer_auth, deployed["id"]
        )
        self.assertEqual(len(metrics["metrics"]), 2)
        self.assertEqual(metrics["metrics"][-1]["download_mbps"], 0.001)
        self.assertEqual(metrics["metrics"][-1]["upload_mbps"], 0.0)
        self.assertEqual(metrics["gpu"][0]["utilization_percent"], 0)
        with self.assertRaises(ServiceError) as raised:
            self.f.service.instance_metrics(
                self.f.other_auth, deployed["id"]
            )
        self.assertEqual(raised.exception.status, 404)

    def test_admin_actions_require_admin_and_audit_interruptions(self) -> None:
        with self.assertRaises(ServiceError) as raised:
            self.f.service.admin_overview(self.f.customer_auth)
        self.assertEqual(raised.exception.code, "ADMIN_REQUIRED")
        updated = self.f.service.admin_update_pricing(
            self.f.admin_auth,
            MODEL,
            {
                "gpu_hour_usd": 0.40,
                "vcpu_hour_usd": 0.006,
                "memory_gb_hour_usd": 0.001,
                "storage_gb_hour_usd": 0.0004,
            },
        )
        self.assertEqual(updated["gpu_hour_usd"], 0.4)
        key = self._add_key(self.f.customer_auth)
        deployed = self._deploy(self.f.customer_auth, self._offer(), key)
        with self.assertRaises(ServiceError) as raised:
            self.f.service.admin_transition_instance(
                self.f.admin_auth,
                deployed["id"],
                "stop",
                {"confirm_instance_id": "wrong"},
            )
        self.assertEqual(raised.exception.code, "CONFIRMATION_REQUIRED")
        result = self.f.service.admin_transition_instance(
            self.f.admin_auth,
            deployed["id"],
            "stop",
            {"confirm_instance_id": deployed["id"]},
        )
        self.assertTrue(result["audit_created"])

    def test_passwords_are_hashed_and_login_rate_limit_is_enforced(self) -> None:
        connection = self.f.service._connection()
        try:
            stored = connection.execute(
                "SELECT password_hash FROM users WHERE email = ?",
                ("customer-a@coresome.test",),
            ).fetchone()[0]
        finally:
            connection.close()
        self.assertTrue(stored.startswith("scrypt$"))
        self.assertNotIn("Customer-A-Password-42!", stored)
        for _ in range(5):
            with self.assertRaises(ServiceError):
                self.f.service.login(
                    {
                        "email": "customer-a@coresome.test",
                        "password": "incorrect-password",
                    }
                )
        with self.assertRaises(ServiceError) as raised:
            self.f.service.login(
                {
                    "email": "customer-a@coresome.test",
                    "password": "Customer-A-Password-42!",
                }
            )
        self.assertEqual(raised.exception.code, "RATE_LIMITED")

    def test_session_tokens_are_hashed_and_expiry_is_enforced(self) -> None:
        login = self.f.service.login(
            {
                "email": "customer-a@coresome.test",
                "password": "Customer-A-Password-42!",
            }
        )
        token = login["session_token"]
        connection = self.f.service._connection()
        try:
            row = connection.execute(
                "SELECT * FROM sessions WHERE token_hash = ?",
                (token_hash(token),),
            ).fetchone()
            self.assertIsNotNone(row)
            self.assertNotEqual(row["token_hash"], token)
            self.assertEqual(len(row["token_hash"]), 64)
            connection.execute(
                "UPDATE sessions SET expires_at = ? WHERE token_hash = ?",
                (time.time() - 1, row["token_hash"]),
            )
        finally:
            connection.close()
        self.assertIsNone(self.f.service.authenticate(token))


if __name__ == "__main__":
    unittest.main()
