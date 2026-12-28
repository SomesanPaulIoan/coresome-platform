from __future__ import annotations

import json
import http.cookiejar
import os
import signal
import socket
import ssl
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.request
import urllib.error
import uuid
from concurrent.futures import Future, ThreadPoolExecutor
from decimal import Decimal
from pathlib import Path
from unittest import mock

from commercial.config import load_config
from commercial.infra import InfraError
from commercial.security import token_hash, totp_code
from commercial.server import CommercialHTTPServer, Handler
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
        self.standard_policy = {
            "vcpus_per_gpu": 8,
            "ram_ratio_to_nominal_vram": 1.0,
            "included_storage_gib_per_gpu": 20,
            "policy_version": 1,
            "updated_at": "2026-12-18T00:00:00Z",
        }
        self.notification_settings: dict | None = None
        self.notification_tests: list[dict] = []
        self.notification_external: dict | None = None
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
                    "driver_version": "580.178.04",
                    "vram_mb": 24564,
                    "vram_used_mb": 512 if index == 1 else 1,
                    "gpu_utilization_percent": 37 if index == 1 else 0,
                    "gpu_utilization_reported_percent": 37
                    if index == 1
                    else 0,
                    "gpu_utilization_quality": "measured",
                    "gpu_utilization_reason": None,
                    "gpu_performance_state": "P2" if index == 1 else "P8",
                    "gpu_compute_process_count": 1 if index == 1 else 0,
                    "telemetry_collected_at": "2026-12-18T00:00:00Z",
                    "last_seen": "2026-12-18T00:00:00Z",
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
        data = json.loads(json.dumps(self.overview_data))
        merged = {
            item["id"]: item for item in data.get("instances", [])
        }
        for instance_id, instance in self.instances.items():
            merged[instance_id] = json.loads(json.dumps(instance))
        data["instances"] = list(merged.values())
        return data

    def operations_status(self) -> dict:
        return {
            "controller": {"state": "running", "database_integrity": "ok"},
            "backup": {"integrity": "ok"},
            "monitor": {"ok": True},
        }

    def gpu_events(self) -> list[dict]:
        return []

    def host_operator_state(self, host_id: str, payload: dict) -> dict:
        self.calls.append(("host_operator_state", host_id, payload))
        return {
            "host_id": host_id,
            "operator_state": payload["state"],
            "scheduling_enabled": payload["state"] == "NORMAL",
            "reason": payload["reason"],
        }

    def gpu_operator_state(self, gpu_uuid: str, payload: dict) -> dict:
        self.calls.append(("gpu_operator_state", gpu_uuid, payload))
        return {
            "gpu_uuid": gpu_uuid,
            "action": payload["action"],
            "operator_quarantine": payload["action"] == "quarantine",
            "sanitization_status": payload.get(
                "sanitization_status", "qualified_unsanitized"
            ),
        }

    def standard_package_policy(self) -> dict:
        return dict(self.standard_policy)

    def update_standard_package_policy(self, payload: dict) -> dict:
        self.standard_policy.update(
            {
                "vcpus_per_gpu": int(payload["vcpus_per_gpu"]),
                "ram_ratio_to_nominal_vram": float(
                    payload["ram_ratio_to_nominal_vram"]
                ),
                "included_storage_gib_per_gpu": int(
                    payload["included_storage_gib_per_gpu"]
                ),
                "policy_version": int(self.standard_policy["policy_version"]) + 1,
            }
        )
        return dict(self.standard_policy)

    def update_notification_settings(self, settings: dict) -> dict:
        self.calls.append(("update_notification_settings",))
        self.notification_settings = json.loads(json.dumps(settings))
        return {"settings": self.notification_settings}

    def notification_status(self) -> dict:
        self.calls.append(("notification_status",))
        return {
            "settings": self.notification_settings,
            "external": self.notification_external,
            "test_requests": list(self.notification_tests),
        }

    def enqueue_notification_test(self, request_id: str, *, actor: str) -> dict:
        self.calls.append(("enqueue_notification_test", request_id, actor))
        request = {
            "id": request_id,
            "status": "queued",
            "requested_by": actor,
        }
        self.notification_tests.insert(0, request)
        return request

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
        overview_gpus = {
            str(gpu.get("uuid")): gpu
            for gpu in self.overview_data.get("gpus", [])
        }
        models = {
            uuid: str(
                (overview_gpus.get(uuid) or {}).get("model") or MODEL
            )
            for uuid in gpu_uuids
        }
        vram_by_uuid = {
            uuid: int(
                (overview_gpus.get(uuid) or {}).get("vram_mb") or 24564
            )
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
                    "vram_mb": vram_by_uuid[uuid],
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
            "host_key_fingerprint": "SHA256:test-host-fingerprint",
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


class FakeGateway:
    def __init__(self) -> None:
        self.grants: list[dict] = []
        self.revocations: list[dict] = []

    def create_grant(self, payload: dict) -> dict:
        self.grants.append(dict(payload))
        return {
            "id": "grant-test",
            "url": "https://workspace.example.test/connect#single-use-code",
            "expires_at": time.time() + 60,
        }

    def revoke_scope(self, **payload) -> dict:
        self.revocations.append(payload)
        return {"revoked_sessions": 1}


class CommercialPublicConfigTests(unittest.TestCase):
    def test_public_origins_and_workspace_map_are_validated(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            path = root / "config.json"
            payload = {
                "database": str(root / "commercial.db"),
                "migrations_dir": str(root / "migrations"),
                "static_dir": str(root / "static"),
                "public_origin": "http://100.119.169.43:8443",
                "admin_origin": "https://31.97.46.227:8443",
                "allowed_origins": ["https://31.97.46.227:8443"],
                "secure_origins": ["https://31.97.46.227:8443"],
                "trusted_forwarded_hosts": ["31.97.46.227:8443"],
                "workspace_origin_map": {
                    "http://100.119.169.43:8443": {
                        "terminal": "https://gateway.private.ts.net:9444",
                        "files": "https://gateway.private.ts.net:9444",
                        "jupyter": "https://gateway.private.ts.net:9445",
                    },
                    "https://31.97.46.227:8443": {
                        "terminal": "https://31.97.46.227:8443",
                        "files": "https://31.97.46.227:8443",
                        "jupyter": "https://srv1988733.hstgr.cloud:9445",
                    },
                },
                "infra": {
                    "base_url": "https://127.0.0.2:29444",
                    "ca_cert": "/tmp/ca",
                    "token_file": "/tmp/token",
                },
            }
            path.write_text(json.dumps(payload), encoding="utf-8")
            loaded = load_config(path)
            self.assertEqual(
                loaded["admin_origin"],
                "http://100.119.169.43:8443",
            )
            self.assertEqual(
                loaded["secure_origins"],
                ["https://31.97.46.227:8443"],
            )
            self.assertEqual(
                loaded["workspace_origin_map"][
                    "https://31.97.46.227:8443"
                ]["jupyter"],
                "https://srv1988733.hstgr.cloud:9445",
            )
            payload["admin_origin"] = "http://unapproved-admin.example:8443"
            path.write_text(json.dumps(payload), encoding="utf-8")
            with self.assertRaisesRegex(RuntimeError, "admin_origin"):
                load_config(path)
            payload.pop("admin_origin")
            payload["secure_origins"] = ["https://not-allowed.example"]
            path.write_text(json.dumps(payload), encoding="utf-8")
            with self.assertRaisesRegex(RuntimeError, "allowed_origins"):
                load_config(path)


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
            "location_labels": {"rig2": "Bistrița, Romania"},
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
        self._fund_test_account(self.customer_auth, 50)
        self._fund_test_account(self.other_auth, 50)

    def legal_registration_fields(self) -> dict[str, object]:
        return {
            "accept_terms": True,
            "acknowledge_privacy": True,
            "terms_version": self.config["billing"]["terms_version"],
            "privacy_version": self.config["billing"]["privacy_version"],
        }

    def _auth(self, email: str, password: str) -> dict:
        login = self.service.login({"email": email, "password": password})
        auth = self.service.authenticate(login["session_token"])
        assert auth is not None
        return auth

    def _fund_test_account(self, auth: dict, amount: int) -> None:
        user_id = str(auth["user"]["id"])
        self.service.billing.manual_adjust_real_credit(
            user_id,
            amount_usd=str(amount),
            entry_type="ADMIN_ADJUSTMENT",
            reason="Fund isolated automated test account",
            actor="isolated-test-fixture",
            idempotency_key=f"fixture:{user_id}:{uuid.uuid4()}",
        )

    def close(self) -> None:
        self.temp.cleanup()


class CommercialPlatformTests(unittest.TestCase):
    def setUp(self) -> None:
        self.f = CommercialFixture()

    def tearDown(self) -> None:
        self.f.close()

    def test_public_catalog_coalesces_only_an_inflight_inventory_read(self) -> None:
        reading = threading.Event()
        joined = threading.Event()
        release = threading.Event()

        class ObservedFuture(Future):
            def result(self, timeout=None):
                joined.set()
                return super().result(timeout)

        def overview():
            reading.set()
            self.assertTrue(release.wait(5))
            return {"generated_at": 1}

        with (
            mock.patch("commercial.service.Future", ObservedFuture),
            mock.patch.object(self.f.service.infra, "overview", side_effect=overview) as fetch,
            ThreadPoolExecutor(max_workers=2) as pool,
        ):
            first = pool.submit(self.f.service._catalog_overview)
            self.assertTrue(reading.wait(5))
            second = pool.submit(self.f.service._catalog_overview)
            try:
                self.assertTrue(joined.wait(5))
            finally:
                release.set()
            self.assertEqual(first.result(5), {"generated_at": 1})
            self.assertEqual(second.result(5), {"generated_at": 1})
            fetch.assert_called_once_with()
            fetch.side_effect = [
                InfraError(503, "Unavailable during test"),
                {"generated_at": 2},
            ]
            with self.assertRaises(ServiceError):
                self.f.service._catalog_overview()
            self.assertEqual(self.f.service._catalog_overview(), {"generated_at": 2})

    def test_public_offer_read_keeps_existing_metadata_when_inventory_is_unchanged(self) -> None:
        offer_id = self._offer()["id"]
        connection = self.f.service._connection()
        try:
            with self.f.service.database.transaction(connection):
                connection.execute(
                    "UPDATE offers SET updated_at = 1 WHERE public_id = ?",
                    (offer_id,),
                )
            self.assertEqual(self._offer()["id"], offer_id)
            updated_at = connection.execute(
                "SELECT updated_at FROM offers WHERE public_id = ?", (offer_id,),
            ).fetchone()[0]
            self.assertEqual(updated_at, 1)
        finally:
            connection.close()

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
            "storage_gb": 20,
            "ssh_key_id": key["id"],
            "env": {"EXP": "test"},
        }
        payload.update(overrides)
        try:
            quote = self.f.service.pricing_quote(
                payload["offer_id"],
                payload["template_id"],
                gpu_count=int(payload["gpu_count"]),
                storage_gb=int(payload["storage_gb"]),
            )
            payload["expected_pricing_version"] = quote["pricing_version"]
            payload["expected_policy_version"] = quote["policy_version"]
            payload["expected_hourly_usd"] = quote["totals"][
                "per_hour_usd"
            ]
        except ServiceError:
            payload.setdefault("expected_pricing_version", 1)
            payload.setdefault("expected_policy_version", 1)
            payload.setdefault("expected_hourly_usd", 0)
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
        self.assertEqual(offer["supported_gpu_counts"], [1, 2, 3])
        self.assertEqual(offer["capacity_shortfall"], 0)
        self.assertEqual(
            offer["availability_details"]["standard_package_rentable"], 4
        )
        self.assertEqual(
            offer["availability_details"]["internal_only"], 1
        )
        self.assertEqual(offer["location"], "Bistrița, Romania")
        self.assertEqual(offer["location_id"], "loc_bistrita")
        self.assertTrue(
            any("reserved or rented" in reason for reason in offer["availability_reasons"])
        )
        self.assertNotIn("host_id", json.dumps(offer))
        self.assertNotIn("GPU-fake", json.dumps(offer))
        self.assertEqual(
            overview["fleet"],
            {
                "qualified_gpu_count": 4,
                "available_gpu_count": 3,
                "hosts_with_offers": 1,
            },
        )
        connection = self.f.service._connection()
        try:
            connection.execute(
                """
                INSERT INTO offers(
                    public_id, host_id, model, nominal_vram_mb,
                    created_at, updated_at, active, pricing_mode,
                    gpu_models_json
                ) VALUES (?, 'rig2', 'Mixed NVIDIA GPUs', 24564,
                          strftime('%s','now'), strftime('%s','now'),
                          1, 'mixed_rates', ?)
                """,
                ("off_mixed_overlap_test", json.dumps([MODEL])),
            )
        finally:
            connection.close()
        overlapping = self.f.service.public_offers()
        self.assertEqual(overlapping["count"], 1)
        self.assertEqual(
            overlapping["fleet"],
            {
                "qualified_gpu_count": 4,
                "available_gpu_count": 3,
                "hosts_with_offers": 1,
            },
        )
        connection = self.f.service._connection()
        try:
            connection.execute(
                "DELETE FROM offers WHERE public_id = ?",
                ("off_mixed_overlap_test",),
            )
            connection.execute(
                """
                UPDATE offers
                SET active = 1, updated_at = strftime('%s','now')
                WHERE host_id = 'rig2' AND model = ?
                """,
                (MODEL,),
            )
        finally:
            connection.close()
        status = self.f.service.public_status()
        locations = {item["id"]: item for item in status["locations"]}
        self.assertEqual(status["fleet"]["locations_total"], 2)
        self.assertEqual(locations["loc_bistrita"]["name"], "Bistrița, Romania")
        self.assertEqual(locations["loc_bistrita"]["hosts_total"], 1)
        self.assertEqual(locations["loc_nasaud"]["name"], "Năsăud, Romania")
        self.assertEqual(locations["loc_nasaud"]["hosts_total"], 0)
        self.assertEqual(
            self.f.service.public_offers({"location": "Bistrița"})["count"],
            1,
        )
        self.assertEqual(
            self.f.service.public_offers({"location": "Năsăud"})["count"],
            0,
        )

    def test_marketplace_exposes_standard_package_capacity_shortfall(self) -> None:
        self.f.infra.overview_data["hosts"][0]["usable_vcpus"] = 24
        offer = self.f.service.public_offers()["offers"][0]
        self.assertEqual(offer["hardware_qualified_count"], 4)
        self.assertEqual(offer["capacity_shortfall"], 0)
        self.assertEqual(
            offer["availability_details"][
                "standard_package_capacity_shortfall"
            ],
            1,
        )
        self.assertTrue(
            any(
                "capacity-balanced CPU/RAM package"
                in reason
                for reason in offer["availability_reasons"]
            )
        )

    def test_partial_occupancy_can_quote_the_last_adaptive_ubuntu_gpu(self) -> None:
        # Four of the five host GPUs are already rented with their generous
        # standard package. The fifth remains safely allocatable at the
        # documented 2 vCPU / 8 GiB minimum package and must not be hidden by
        # the legacy one-GPU qualification minimum.
        self.f.infra.overview_data["gpus"][4]["commercial_qualified"] = True
        for index in range(4):
            self.f.infra.overview_data["gpus"][index]["state"] = "RENTED"
            self.f.infra.overview_data["gpus"][index]["instance_id"] = "bulk"
        self.f.infra.overview_data["instances"] = [
            {
                "id": "bulk",
                "host_id": "rig2",
                "status": "READY",
                "vcpus": 32,
                "memory_mb": 96 * 1024,
                "disk_gb": 80,
                "storage_bytes": 80 * 1024**3,
                "gpus": [],
            }
        ]
        host = self.f.infra.overview_data["hosts"][0]
        host["usable_vcpus"] = 42
        host["usable_memory_mb"] = 113_129
        host["storage"]["remaining_uncommitted_bytes"] = 1500 * 1024**3
        offer = self.f.service.public_offers()["offers"][0]
        limits = self.f.service.configuration_constraints(
            offer["id"], "ubuntu-cuda", 1
        )["limits"]
        self.assertEqual(limits["available_standard_slots"], 1)
        self.assertEqual(limits["recommended_vcpus_per_gpu"], 8)
        self.assertEqual(limits["recommended_memory_gib_per_gpu"], 12)
        quote = self.f.service.pricing_quote(
            offer["id"],
            "ubuntu-cuda",
            gpu_count=1,
            storage_gb=20,
        )
        self.assertEqual(quote["configuration"]["vcpus"], 8)
        self.assertEqual(quote["configuration"]["memory_mb"], 12 * 1024)
        self.assertTrue(quote["configuration"]["adaptive_package"])

    def test_timestamps_are_serialized_and_legacy_formats_are_normalized(self) -> None:
        service = self.f.service
        expected = "2023-11-14T22:13:20Z"
        self.assertEqual(service._iso(1_700_000_000), expected)
        self.assertEqual(service._iso(1_700_000_000_000), expected)
        self.assertEqual(service._iso("1700000000"), expected)
        self.assertEqual(
            service._iso("2023-11-14T23:13:20+01:00"), expected
        )
        self.assertIsNone(service._iso(None))
        self.assertIsNone(service._iso(""))
        self.assertIsNone(service._iso("not-a-timestamp"))
        self.assertIsNone(service._iso(float("nan")))

        self.assertRegex(
            self.f.customer_auth["user"]["created_at"],
            r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$",
        )
        events = service.account_events(self.f.customer_auth)
        self.assertTrue(events)
        for event in events:
            self.assertRegex(
                event["created_at"],
                r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$",
            )

    def test_security_activity_paginates_and_filters_owner_events(self) -> None:
        service = self.f.service
        first = service.account_events(
            self.f.customer_auth, limit=1, offset=0
        )
        second = service.account_events(
            self.f.customer_auth, limit=1, offset=1
        )
        self.assertEqual(len(first), 1)
        self.assertEqual(len(second), 1)
        self.assertNotEqual(first[0]["id"], second[0]["id"])
        auth_events = service.account_events(
            self.f.customer_auth, action_prefix="auth"
        )
        self.assertTrue(auth_events)
        self.assertTrue(all(item["action"].startswith("auth.") for item in auth_events))
        self.assertEqual(
            service.account_events(
                self.f.customer_auth, outcome="failure"
            ),
            [],
        )
        with self.assertRaises(ServiceError) as raised:
            service.account_events(
                self.f.customer_auth, action_prefix="auth;drop"
            )
        self.assertEqual(raised.exception.code, "INVALID_EVENT_CATEGORY")

    def test_template_catalog_uses_exact_host_model_count_and_driver_scope(self) -> None:
        offer = self._offer()
        catalog = self.f.service.public_templates(
            self.f.customer_auth,
            offer_id=offer["id"],
            gpu_count=1,
        )
        templates = {item["id"]: item for item in catalog["templates"]}
        self.assertTrue(templates["pytorch-cuda"]["compatible"])
        self.assertTrue(templates["pytorch-cuda"]["deployable_for_current_account"])
        self.assertTrue(
            next(
                check
                for check in templates["pytorch-cuda"]["qualification_checks"]
                if check["code"] == "host_resources"
            )["passed"]
        )
        self.assertNotIn("GPU-fake", json.dumps(catalog))

        two_gpu = self.f.service.public_templates(
            self.f.customer_auth,
            offer_id=offer["id"],
            gpu_count=2,
        )
        two_templates = {item["id"]: item for item in two_gpu["templates"]}
        self.assertTrue(two_templates["jupyterlab"]["compatible"])
        self.assertTrue(two_templates["jupyterlab"]["deployable_for_current_account"])
        self.assertEqual(
            two_templates["jupyterlab"]["max_compatible_gpu_count"], 3
        )
        self.assertEqual(
            two_templates["jupyterlab"]["compatible_gpu_counts"], [1, 2, 3]
        )

        for gpu in self.f.infra.overview_data["gpus"]:
            gpu["model"] = "NVIDIA GeForce RTX 5080"
        offers = self.f.service.public_offers()["offers"]
        rig2_5080 = next(
            item
            for item in offers
            if item["model"] == "NVIDIA GeForce RTX 5080"
        )
        exact_offer = self.f.service.public_templates(
            self.f.customer_auth,
            offer_id=rig2_5080["id"],
            gpu_count=1,
        )
        exact = {item["id"]: item for item in exact_offer["templates"]}
        self.assertFalse(exact["pytorch-cuda"]["compatible"])
        self.assertEqual(
            exact["pytorch-cuda"]["disabled_reason"],
            "This template has not been qualified on this exact host, GPU family, and GPU count.",
        )

        for gpu in self.f.infra.overview_data["gpus"]:
            gpu["model"] = MODEL
            gpu["driver_version"] = "570.0.0"
        driver_catalog = self.f.service.public_templates(
            self.f.customer_auth,
            offer_id=offer["id"],
            gpu_count=1,
        )
        driver_templates = {item["id"]: item for item in driver_catalog["templates"]}
        self.assertFalse(driver_templates["pytorch-cuda"]["compatible"])
        self.assertIn(
            "outside the qualified range",
            driver_templates["pytorch-cuda"]["disabled_reason"],
        )

    def test_unscoped_template_catalog_is_safe_for_public_gpu_cloud_filters(self) -> None:
        catalog = self.f.service.public_templates(None)
        templates = {item["id"]: item for item in catalog["templates"]}
        self.assertIsNone(catalog["offer_id"])
        self.assertIsNone(catalog["gpu_count"])
        self.assertGreaterEqual(len(templates), 10)
        self.assertIn("ubuntu-cuda", templates)
        self.assertIn("vllm-cuda", templates)
        for template in templates.values():
            self.assertIsInstance(template["max_gpu_count"], int)
            self.assertGreaterEqual(template["max_gpu_count"], 1)
            self.assertFalse(template["compatible"])
            self.assertEqual(
                template["disabled_reason"],
                "Select a GPU offer and quantity to check compatibility.",
            )

    def test_admin_origin_is_exposed_only_to_administrators(self) -> None:
        self.assertEqual(
            self.f.admin_auth["user"]["admin_origin"],
            "https://100.119.169.43:8443",
        )
        self.assertNotIn("admin_origin", self.f.customer_auth["user"])

    def test_template_declared_count_max_is_enforced_in_catalog_and_quote(self) -> None:
        self.f.infra.overview_data["instances"] = []
        for gpu in self.f.infra.overview_data["gpus"]:
            gpu["state"] = "MINING"
            gpu["instance_id"] = None
        offer = self._offer()
        catalog = self.f.service.public_templates(
            self.f.customer_auth,
            offer_id=offer["id"],
            gpu_count=4,
        )
        templates = {item["id"]: item for item in catalog["templates"]}
        self.assertFalse(templates["pytorch-cuda"]["compatible"])
        self.assertIn(
            "Choose 1–3 GPUs",
            templates["pytorch-cuda"]["disabled_reason"],
        )
        self.assertNotIn(
            4, templates["pytorch-cuda"]["compatible_gpu_counts"]
        )
        self.assertTrue(templates["ubuntu-cuda"]["compatible"])
        self.assertEqual(templates["ubuntu-cuda"]["browser_mode"], "terminal")
        self.assertIn(4, templates["ubuntu-cuda"]["compatible_gpu_counts"])
        with self.assertRaises(ServiceError) as raised:
            self.f.service.pricing_quote(
                offer["id"],
                "pytorch-cuda",
                gpu_count=4,
                storage_gb=80,
            )
        self.assertEqual(raised.exception.code, "INVALID_GPU_COUNT")

    def test_application_catalog_and_guided_workspace_grant(self) -> None:
        catalog = self.f.service.public_apps()
        self.assertTrue(catalog["owned_infrastructure"])
        self.assertNotIn("comfyui", {item["id"] for item in catalog["apps"]})
        jupyter = next(
            item for item in catalog["apps"] if item["id"] == "jupyterlab"
        )
        self.assertTrue(jupyter["deployable"])
        self.assertTrue(jupyter["compatible_configurations"])
        for setup in jupyter["compatible_configurations"]:
            if setup["available"]:
                for resource in ("included_vcpus", "included_memory_gib", "included_storage_gib"):
                    self.assertGreater(setup[resource], 0)
        self.assertNotIn("host_id", json.dumps(jupyter))

        catalog = self.f.service.public_apps()
        ollama = next(item for item in catalog["apps"] if item["id"] == "ollama")
        self.assertTrue(ollama["deployable"])
        self.assertEqual(ollama["browser_mode"], "guided")
        self.assertEqual(
            ollama["compatible_configurations"][0]["location"],
            "Bistrița, Romania",
        )

        key = self._add_key(self.f.customer_auth)
        offer = self._offer()
        quote = self.f.service.pricing_quote(
            offer["id"], "ollama", gpu_count=1, storage_gb=20
        )
        deployed = self._deploy(
            self.f.customer_auth,
            offer,
            key,
            template_id="ollama",
            ssh_key_id="",
        )
        self.assertEqual(
            deployed["pricing"]["totals"], quote["totals"]
        )
        self.assertEqual(
            deployed["pricing"]["policy_version"], quote["policy_version"]
        )
        infra_id = next(iter(self.f.infra.instances))
        self.f.infra.make_ready(infra_id)
        self.f.service.instance_detail(self.f.customer_auth, deployed["id"])
        self.f.service.gateway = FakeGateway()
        infra_before_grant = len(self.f.infra.instances)
        grant = self.f.service.create_workspace_grant(
            self.f.customer_auth,
            deployed["id"],
            {"tool": "application"},
        )
        self.assertEqual(len(self.f.infra.instances), infra_before_grant)
        self.assertEqual(grant["tool"], "application")
        gateway_payload = self.f.service.gateway.grants[-1]
        self.assertEqual(gateway_payload["tool"], "jupyter")
        self.assertEqual(gateway_payload["application_kind"], "ollama")
        connection = self.f.service._connection()
        try:
            stored = connection.execute(
                "SELECT tool, application_kind FROM workspace_sessions WHERE id = ?",
                (gateway_payload["authorization_id"],),
            ).fetchone()
        finally:
            connection.close()
        self.assertEqual(stored["tool"], "jupyter")
        self.assertEqual(stored["application_kind"], "ollama")
        authorized = self.f.service.authorize_workspace_session(
            gateway_payload["authorization_id"]
        )
        self.assertTrue(authorized["active"])
        self.assertEqual(authorized["application_kind"], "ollama")
        with self.assertRaises(ServiceError) as raised:
            self.f.service.create_workspace_grant(
                self.f.other_auth,
                deployed["id"],
                {"tool": "application"},
            )
        self.assertEqual(raised.exception.status, 404)

    def test_invite_registration_is_approved_and_deployable_after_email_verification(self) -> None:
        invite = self.f.service.admin_create_invite(
            self.f.admin_auth,
            {"email": "pending@coresome.test", "ttl_hours": 2},
        )["invite_code"]
        verification_token = "verify-token-" + "x" * 32
        with mock.patch(
            "commercial.service.new_token", return_value=verification_token
        ):
            accepted = self.f.service.register(
                {
                    "email": "pending@coresome.test",
                    "display_name": "Pending User",
                    "password": "Pending-User-Password-42!",
                    "confirm_password": "Pending-User-Password-42!",
                    "invite_code": invite,
                    **self.f.legal_registration_fields(),
                }
            )
        self.assertTrue(accepted["accepted"])
        self.assertIn("Account activated", accepted["message"])
        self.assertNotIn("administrator must approve", accepted["message"])
        connection = self.f.service._connection()
        try:
            user = connection.execute(
                "SELECT id, status, email_verified, approved_at "
                "FROM users WHERE email = 'pending@coresome.test'"
            ).fetchone()
            self.assertEqual(user["status"], "APPROVED")
            self.assertEqual(int(user["email_verified"]), 0)
            self.assertIsNotNone(user["approved_at"])
        finally:
            connection.close()
        auth = self.f._auth(
            "pending@coresome.test", "Pending-User-Password-42!"
        )
        self.assertEqual(auth["user"]["status"], "APPROVED")
        self.assertFalse(auth["user"]["can_deploy"])
        key = self._add_key(auth)
        offer = self._offer()
        with self.assertRaises(ServiceError) as raised:
            self._deploy(auth, offer, key)
        self.assertEqual(raised.exception.code, "EMAIL_VERIFICATION_REQUIRED")

        self.f.service.verify_email({"token": verification_token})
        auth = self.f._auth(
            "pending@coresome.test", "Pending-User-Password-42!"
        )
        self.assertTrue(auth["user"]["can_deploy"])
        self.f._fund_test_account(auth, 50)
        deployed = self._deploy(auth, offer, key)
        self.assertEqual(deployed["status"], "PROVISIONING")

    def test_deployment_reserve_discloses_only_current_spendable_credit_before_reserving(self):
        auth = self.f.customer_auth
        key, offer = self._add_key(auth), self._offer()
        with mock.patch.object(self.f.service.billing, "minimum_deployment_balance", return_value=Decimal("1.40")):
            for balances in ([Decimal("0")], [Decimal("3"), Decimal("1.39999999")]):
                with mock.patch.object(self.f.service, "_available_funding_balance", side_effect=balances):
                    with self.assertRaises(ServiceError) as error:
                        self._deploy(auth, offer, key)
                self.assertEqual(error.exception.status, 402)
                self.assertEqual(error.exception.code, "INSUFFICIENT_SERVICE_CREDIT")
                available = "0.00" if not balances[-1] else "1.39999999"
                self.assertEqual(error.exception.details,
                                 {"minimum_reserve_usd":"1.40", "spendable_credit_usd":available})
                self.assertIn("USD " + available, str(error.exception))
                self.assertFalse(self.f.infra.instances)

    def test_deploy_is_idempotent_and_cross_account_access_is_hidden(self) -> None:
        key_a = self._add_key(self.f.customer_auth)
        key_b = self._add_key(self.f.other_auth)
        offer = self._offer()
        payload = {
            "name": "owned-instance",
            "offer_id": offer["id"],
            "template_id": "pytorch-cuda",
            "gpu_count": 1,
            "storage_gb": 20,
            "ssh_key_id": key_a["id"],
        }
        quote = self.f.service.pricing_quote(
            offer["id"],
            "pytorch-cuda",
            gpu_count=1,
            storage_gb=20,
        )
        payload["expected_pricing_version"] = quote["pricing_version"]
        payload["expected_policy_version"] = quote["policy_version"]
        payload["expected_hourly_usd"] = quote["totals"]["per_hour_usd"]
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
        self.assertEqual(
            create_calls[0][1]["template_qualification"]["qualification_id"],
            "qual-pytorch-rig2-4090-p2b2",
        )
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
                gpu_count=2,
                storage_gb=20,
            )
        self.assertEqual(raised.exception.code, "INVALID_STORAGE")
        with self.assertRaises(ServiceError) as raised:
            self._deploy(
                self.f.customer_auth,
                offer,
                key,
                storage_gb=8000,
            )
        self.assertEqual(raised.exception.code, "RESOURCE_LIMIT_CHANGED")
        self.assertNotIn(
            "create", [call[0] for call in self.f.infra.calls]
        )

    def test_browser_only_deploy_and_workspace_grants_are_instance_scoped(self) -> None:
        gateway = FakeGateway()
        self.f.service.gateway = gateway
        offer = self._offer()
        deployed = self._deploy(
            self.f.customer_auth,
            offer,
            {"id": ""},
            name="browser-only-instance",
        )
        self.assertEqual(
            self.f.service.list_ssh_keys(self.f.customer_auth), []
        )
        infra_id = next(iter(self.f.infra.instances))
        self.f.infra.make_ready(infra_id, gpu_seconds=10)
        detail = self.f.service.instance_detail(
            self.f.customer_auth, deployed["id"]
        )
        self.assertIsNone(detail["ssh"])
        self.assertTrue(detail["workspace"]["available"])
        self.assertFalse(detail["workspace"]["personal_ssh_available"])
        self.assertTrue(detail["workspace"]["tools"]["terminal"])
        self.assertTrue(detail["workspace"]["tools"]["files"])
        grant = self.f.service.create_workspace_grant(
            self.f.customer_auth,
            deployed["id"],
            {"tool": "terminal"},
        )
        self.assertTrue(grant["single_use"])
        self.assertIn("#single-use-code", grant["connect_url"])
        self.assertEqual(len(gateway.grants), 1)
        authorization_id = gateway.grants[0]["authorization_id"]
        active = self.f.service.authorize_workspace_session(
            authorization_id
        )
        self.assertTrue(active["active"])
        self.assertEqual(active["infra_instance_id"], infra_id)
        self.assertEqual(active["deployment_id"], deployed["id"])
        with self.assertRaises(ServiceError) as raised:
            self.f.service.create_workspace_grant(
                self.f.other_auth,
                deployed["id"],
                {"tool": "files"},
            )
        self.assertEqual(raised.exception.status, 404)
        self.f.service.stop_instance(
            self.f.customer_auth, deployed["id"]
        )
        self.assertFalse(
            self.f.service.authorize_workspace_session(
                authorization_id
            )["active"]
        )
        self.assertTrue(
            any(
                item.get("deployment_id") == deployed["id"]
                for item in gateway.revocations
            )
        )

    def test_public_origin_mapping_selects_grant_origin_and_fails_closed(self) -> None:
        gateway = FakeGateway()
        self.f.service.gateway = gateway
        public_origin = "https://31.97.46.227:8443"
        jupyter_origin = "https://srv1988733.hstgr.cloud:9445"
        private_origin = "https://100.119.169.43:8443"
        self.f.service.config["workspace_origin_map"] = {
            private_origin: {
                "terminal": "https://gateway.private.ts.net:9444",
                "files": "https://gateway.private.ts.net:9444",
                "jupyter": "https://gateway.private.ts.net:9445",
            },
            public_origin: {
                "terminal": public_origin,
                "jupyter": jupyter_origin,
            },
        }
        deployed = self._deploy(
            self.f.customer_auth,
            self._offer(),
            {"id": ""},
            name="public-origin-instance",
        )
        infra_id = next(iter(self.f.infra.instances))
        self.f.infra.make_ready(infra_id, gpu_seconds=10)
        grant = self.f.service.create_workspace_grant(
            self.f.customer_auth,
            deployed["id"],
            {"tool": "terminal"},
            browser_origin=public_origin,
        )
        self.assertTrue(grant["single_use"])
        self.assertEqual(gateway.grants[-1]["grant_origin"], public_origin)
        with self.assertRaises(ServiceError) as raised:
            self.f.service.create_workspace_grant(
                self.f.customer_auth,
                deployed["id"],
                {"tool": "files"},
                browser_origin=public_origin,
            )
        self.assertEqual(
            raised.exception.code, "WORKSPACE_ORIGIN_UNAVAILABLE"
        )
        with self.assertRaises(ServiceError) as raised:
            self.f.service.create_workspace_grant(
                self.f.customer_auth,
                deployed["id"],
                {"tool": "terminal"},
                browser_origin="https://evil.example",
            )
        self.assertEqual(raised.exception.code, "INVALID_ORIGIN")

    def test_ready_usage_creates_authoritative_real_ledger_charge(self) -> None:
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
        self.assertEqual(
            detail["ssh"]["host_key_fingerprint"],
            "SHA256:test-host-fingerprint",
        )
        self.assertIn(
            "Never disable host-key checking",
            detail["ssh"]["host_key_verification"],
        )
        summary = self.f.service.billing_summary(self.f.customer_auth)
        self.assertEqual(len(summary["usage"]), 1)
        compute = next(
            item
            for item in summary["usage"]
            if item["charge_kind"] == "COMPUTE_RUNNING"
        )
        self.assertAlmostEqual(compute["cost_usd"], 0.35, places=6)
        self.assertAlmostEqual(summary["balance_usd"], 49.65, places=6)
        self.assertAlmostEqual(summary["paid_balance_usd"], 49.65, places=6)
        self.assertLessEqual(
            summary["available_after_open_usage_usd"], summary["balance_usd"]
        )
        self.assertEqual(summary["current_spending_rate_usd"], 0.35)
        self.assertEqual(
            summary["current_spending_totals"]["per_hour_usd"], 0.35
        )
        self.assertEqual(
            summary["current_spending_totals"]["per_24h_usd"], 8.4
        )
        self.assertEqual(summary["billable_reservation_count"], 1)
        self.assertGreater(summary["estimated_remaining_seconds"], 0)
        self.assertAlmostEqual(
            summary["additional_storage_rates"]["per_gib_hour_usd"],
            0.00004167,
            places=8,
        )
        overview = self.f.service.account_overview(self.f.customer_auth)
        self.assertEqual(overview["summary"]["running_instances"], 1)
        self.assertEqual(overview["summary"]["reserved_gpus"], 1)
        self.assertEqual(
            overview["summary"]["current_spending_rate_usd"], 0.35
        )
        self.assertEqual(overview["recent_instances"][0]["id"], deployed["id"])
        # Real usage is metered incrementally with an idempotent ledger key
        # while the interval remains open for later reconciliation.
        self.assertIn(
            "GPU_USAGE",
            [
                item["entry_type"]
                for item in summary["real"]["transactions"]
            ],
        )

    def test_instance_list_skips_unchanged_status_writes(self) -> None:
        key = self._add_key(self.f.customer_auth)
        deployed = self._deploy(
            self.f.customer_auth, self._offer(), key
        )
        with mock.patch.object(
            self.f.service.database,
            "transaction",
            wraps=self.f.service.database.transaction,
        ) as transaction:
            listed = self.f.service.list_instances(self.f.customer_auth)
        self.assertEqual(listed["instances"][0]["id"], deployed["id"])
        transaction.assert_not_called()

    def test_instance_list_persists_ready_transition_without_writer_lock(self) -> None:
        key = self._add_key(self.f.customer_auth)
        deployed = self._deploy(
            self.f.customer_auth, self._offer(), key
        )
        infra_id = next(iter(self.f.infra.instances))
        self.f.infra.make_ready(infra_id, gpu_seconds=10)
        with mock.patch.object(
            self.f.service.database,
            "transaction",
            wraps=self.f.service.database.transaction,
        ) as transaction:
            listed = self.f.service.list_instances(self.f.customer_auth)
        self.assertEqual(listed["instances"][0]["status"], "READY")
        transaction.assert_called_once_with(mock.ANY, immediate=False)
        connection = self.f.service._connection()
        try:
            stored = connection.execute(
                "SELECT status FROM deployments WHERE id = ?",
                (deployed["id"],),
            ).fetchone()
        finally:
            connection.close()
        self.assertEqual(stored["status"], "READY")

    def test_reconciliation_skips_finalized_billed_deployments(self) -> None:
        key = self._add_key(self.f.customer_auth)
        deployed = self._deploy(
            self.f.customer_auth, self._offer(), key
        )
        infra_id = next(iter(self.f.infra.instances))
        self.f.infra.make_ready(infra_id, gpu_seconds=60)
        instance = self.f.infra.instances[infra_id]
        interval = self.f.infra.intervals[0]
        stopped_at = time.time()
        interval["stopped_at"] = stopped_at
        interval["billable_seconds"] = 60
        interval["billable_gpu_seconds"] = 60 * int(instance["gpu_count"])
        instance["status"] = "TERMINATED"
        instance["terminated_at"] = stopped_at
        connection = self.f.service._connection()
        try:
            with self.f.service.database.transaction(connection):
                connection.execute(
                    """
                    UPDATE deployments
                    SET status = 'TERMINATING', terminated_at = ?
                    WHERE id = ?
                    """,
                    (stopped_at, deployed["id"]),
                )
        finally:
            connection.close()
        self.f.service._sync_usage_and_ledger()

        connection = self.f.service._connection()
        try:
            with self.f.service.database.transaction(connection):
                connection.execute(
                    "UPDATE deployments SET status = 'TERMINATED' WHERE id = ?",
                    (deployed["id"],),
                )
            snapshots = connection.execute(
                "SELECT billed, stopped_at FROM usage_snapshots WHERE deployment_id = ?",
                (deployed["id"],),
            ).fetchall()
        finally:
            connection.close()
        self.assertTrue(snapshots)
        self.assertTrue(all(bool(row["billed"]) for row in snapshots))
        self.assertTrue(all(row["stopped_at"] is not None for row in snapshots))

        self.f.service._last_usage_sync_completed_at = 0.0
        with mock.patch.object(
            self.f.service,
            "_bill_usage_snapshot",
            wraps=self.f.service._bill_usage_snapshot,
        ) as bill:
            self.f.service._sync_usage_and_ledger()
        bill.assert_not_called()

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

    def test_workload_names(self):
        for template, name in [("comfyui-video", "wan-video"),
                               ("comfyui-image", "image-studio"),
                               ("pytorch-cuda", "pytorch")]:
            self.assertEqual(self.f.service._instance_name_base(template), name)

    def test_metrics_are_scoped_to_owned_deployment(self) -> None:
        key = self._add_key(self.f.customer_auth)
        offer = self._offer()
        deployed = self._deploy(self.f.customer_auth, offer, key)
        infra_id = next(iter(self.f.infra.instances))
        def readings():
            return self.f.service.instance_metrics(self.f.customer_auth, deployed["id"])

        self.assertEqual(readings()["gpu"], [])
        self.f.infra.make_ready(infra_id)
        now = int(time.time())
        live = self.f.infra.instances[infra_id]
        live["ready_at"] = self.f.service._iso(now - 30)
        gpu = next(g for g in self.f.infra.overview_data["gpus"]
                   if g["uuid"] == live["gpus"][0]["gpu_uuid"])
        gpu.update(instance_id=infra_id, state="RENTED",
                   telemetry_collected_at=self.f.service._iso(now - 1))
        samples = self.f.infra.metrics(infra_id)
        for sample, offset in zip(samples["metrics"], [16, 1]):
            sample["collected_at"] = now - offset
        self.f.infra.metrics = lambda _: samples
        for key, value in [("instance_id", "other"), ("state", "MINING"),
                           ("telemetry_collected_at", None), ("host_id", "other"),
                           ("telemetry_collected_at", now - 16),
                           ("telemetry_collected_at", now - 100),
                           ("telemetry_collected_at", now + 30)]:
            old, gpu[key] = gpu[key], value
            self.assertEqual(readings()["gpu"], [], key)
            gpu[key] = old
        live["ready_at"] = self.f.service._iso(now - 10)
        self.assertEqual(readings()["gpu"], [])
        live["ready_at"] = self.f.service._iso(now - 30)
        metrics = self.f.service.instance_metrics(
            self.f.customer_auth, deployed["id"]
        )
        self.assertEqual(len(metrics["metrics"]), 2)
        self.assertEqual(metrics["metrics"][-1]["download_mbps"], 0.001)
        self.assertEqual(metrics["metrics"][-1]["upload_mbps"], 0.0)
        self.assertEqual(metrics["metrics"][-1]["cpu_percent"], 3.125)
        self.assertEqual(metrics["metrics"][-1]["cpu_raw_percent"], 25)
        self.assertEqual(metrics["metrics"][-1]["cpu_vcpus_entitled"], 8)
        self.assertEqual(metrics["metrics"][-1]["memory_limit_mb"], 24576)
        self.assertEqual(
            metrics["metrics"][-1]["storage_limit_bytes"], 20 * 1024**3
        )
        self.assertEqual(metrics["gpu"][0]["utilization_percent"], 0)
        for gpu in self.f.infra.overview_data["gpus"]:
            gpu["gpu_utilization_percent"] = None
            gpu["gpu_utilization_reported_percent"] = 100
            gpu["gpu_utilization_quality"] = "unreliable"
            gpu["gpu_utilization_reason"] = (
                "Driver reported high utilization while all idle indicators matched"
            )
        unreliable = self.f.service.instance_metrics(
            self.f.customer_auth, deployed["id"]
        )
        self.assertIsNone(unreliable["gpu"][0]["utilization_percent"])
        self.assertEqual(
            unreliable["gpu"][0]["utilization_reported_percent"], 100
        )
        self.assertEqual(
            unreliable["gpu"][0]["utilization_status"], "unreliable"
        )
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
            {"gpu_hour_usd": 0.40},
        )
        self.assertEqual(updated["gpu_hour_usd"], 0.4)
        self.assertEqual(updated["pricing_version"], 3)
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

    def test_admin_overview_reports_standard_package_capacity(self) -> None:
        overview = self.f.service.admin_overview(self.f.admin_auth)
        package = overview["infrastructure"]["standard_package"]
        self.assertEqual(package["hardware_qualified_gpus"], 4)
        self.assertEqual(package["rentable_gpus"], 4)
        self.assertEqual(package["currently_available_gpus"], 3)
        self.assertEqual(package["capacity_shortfall"], 0)
        self.assertEqual(
            overview["infrastructure"]["standard_capacity"],
            [
                {
                    "host_id": "rig2",
                    "hardware_qualified_count": 4,
                    "guaranteed_capacity": 4,
                    "standard_package_capacity": 4,
                    "capacity_shortfall": 0,
                    "standard_package_shortfall": 0,
                }
            ],
        )
        locations = {
            item["id"]: item
            for item in overview["infrastructure"]["locations"]
        }
        self.assertEqual(
            locations["loc_bistrita"]["name"], "Bistrița, Romania"
        )
        self.assertEqual(locations["loc_bistrita"]["hosts"][0]["host_id"], "rig2")
        self.assertEqual(locations["loc_nasaud"]["name"], "Năsăud, Romania")
        self.assertEqual(overview["infrastructure"]["hosts"][0]["location_id"], "loc_bistrita")

    def test_commercial_server_exits_cleanly_on_sigterm(self) -> None:
        ca_file = ssl.get_default_verify_paths().cafile
        self.assertIsNotNone(ca_file)
        self.assertTrue(Path(str(ca_file)).is_file())
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            static = root / "static"
            static.mkdir()
            token = root / "control.token"
            token.write_text("test-token-" + "x" * 48, encoding="utf-8")
            with socket.socket() as listener:
                listener.bind(("127.0.0.1", 0))
                port = int(listener.getsockname()[1])
            config_path = root / "config.json"
            config_path.write_text(
                json.dumps(
                    {
                        "bind": "127.0.0.1",
                        "port": port,
                        "public_origin": "http://127.0.0.1",
                        "database": str(root / "commercial.db"),
                        "migrations_dir": str(
                            ROOT / "commercial" / "migrations"
                        ),
                        "static_dir": str(static),
                        "infra": {
                            "base_url": "https://127.0.0.1:1",
                            "ca_cert": str(ca_file),
                            "token_file": str(token),
                        },
                    }
                ),
                encoding="utf-8",
            )
            environment = {
                **os.environ,
                "CORESOME_COMMERCIAL_CONFIG": str(config_path),
                "PYTHONPATH": str(ROOT),
            }
            process = subprocess.Popen(
                [sys.executable, "-m", "commercial.server"],
                cwd=ROOT,
                env=environment,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
                text=True,
            )
            try:
                deadline = time.monotonic() + 8
                ready = False
                while time.monotonic() < deadline:
                    if process.poll() is not None:
                        break
                    try:
                        with urllib.request.urlopen(
                            f"http://127.0.0.1:{port}/healthz",
                            timeout=0.5,
                        ) as response:
                            ready = response.status == 200
                            if ready:
                                break
                    except Exception:
                        time.sleep(0.05)
                self.assertTrue(
                    ready,
                    "commercial test server did not become healthy",
                )
                process.send_signal(signal.SIGTERM)
                returncode = process.wait(timeout=5)
                if returncode != 0:
                    detail = process.stderr.read() if process.stderr else ""
                    self.fail(
                        f"commercial server exited {returncode}: {detail[-500:]}"
                    )
            finally:
                if process.poll() is None:
                    process.kill()
                    process.wait(timeout=2)
                if process.stderr is not None:
                    process.stderr.close()

    def test_commercial_static_serves_public_media_without_shadowing_spa(self) -> None:
        class StaticHarness:
            def __init__(self, root: Path) -> None:
                self.config = {"static_dir": str(root)}
                self.command = "GET"
                self.status = 0
                self.headers: dict[str, str] = {}
                self.body = b""
                self.json_status = 0
                self.json_payload: object = None
                self.wfile = self

            def send_response(self, status: int) -> None:
                self.status = int(status)

            def send_header(self, name: str, value: str) -> None:
                self.headers[name] = value

            def end_headers(self) -> None:
                return None

            def _common_headers(
                self, *, content_type: str, cache: str = "no-store"
            ) -> None:
                self.headers["Content-Type"] = content_type
                self.headers["Cache-Control"] = cache

            def send_json(self, status: int, payload: object) -> None:
                self.json_status = int(status)
                self.json_payload = payload

            def write(self, value: bytes) -> int:
                self.body += value
                return len(value)

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "assets").mkdir()
            (root / "index.html").write_text(
                "<!doctype html><title>Coresome</title>", encoding="utf-8"
            )
            (root / "workspace-file-manager.webp").write_bytes(
                b"RIFF-test-webp"
            )
            handler = StaticHarness(root)
            Handler._serve_static(
                handler, "/workspace-file-manager.webp"
            )
            self.assertEqual(handler.status, 200)
            self.assertEqual(handler.headers["Content-Type"], "image/webp")
            self.assertEqual(handler.body, b"RIFF-test-webp")
            self.assertEqual(
                handler.headers["Cache-Control"], "public, max-age=86400"
            )
            handler = StaticHarness(root)
            Handler._serve_static(handler, "/dashboard/instances")
            self.assertEqual(handler.status, 200)
            self.assertIn(b"Coresome", handler.body)
            self.assertEqual(
                handler.headers["Content-Type"], "text/html; charset=utf-8"
            )
            handler = StaticHarness(root)
            Handler._serve_static(handler, "/assets/missing.js")
            self.assertEqual(handler.json_status, 404)
            handler = StaticHarness(root)
            Handler._serve_static(
                handler, "/assets/../../secret.txt"
            )
            self.assertEqual(handler.json_status, 404)

    def test_public_https_cookies_are_secure_without_changing_private_http(self) -> None:
        public_origin = "https://31.97.46.227:8443"
        private_origin = "http://100.119.169.43:8443"
        self.f.config.update(
            {
                "allowed_origins": [public_origin, private_origin],
                "secure_origins": [public_origin],
                "trusted_forwarded_hosts": ["31.97.46.227:8443"],
                "cookie_secure": False,
                "session_cookie": "coresome_session",
                "csrf_cookie": "coresome_csrf",
            }
        )
        server = CommercialHTTPServer(
            ("127.0.0.1", 0),
            Handler,
            {"service": self.f.service, "config": self.f.config},
        )
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            port = server.server_address[1]
            body = json.dumps(
                {
                    "email": "customer-a@coresome.test",
                    "password": "Customer-A-Password-42!",
                }
            ).encode("utf-8")

            def login(headers: dict[str, str]) -> object:
                request = urllib.request.Request(
                    f"http://127.0.0.1:{port}/api/v1/auth/login",
                    data=body,
                    headers={"Content-Type": "application/json", **headers},
                    method="POST",
                )
                with urllib.request.urlopen(request, timeout=5) as response:
                    return response.headers

            public_headers = login(
                {
                    "Host": "31.97.46.227:8443",
                    "Origin": public_origin,
                    "X-Forwarded-Proto": "https",
                    "X-Forwarded-For": "203.0.113.10",
                }
            )
            public_cookies = public_headers.get_all("Set-Cookie") or []
            self.assertTrue(public_cookies)
            self.assertTrue(all("; Secure" in value for value in public_cookies))
            self.assertIn(
                "max-age=31536000",
                str(public_headers.get("Strict-Transport-Security", "")).casefold(),
            )
            private_headers = login(
                {
                    "Host": "100.119.169.43:8443",
                    "Origin": private_origin,
                }
            )
            private_cookies = private_headers.get_all("Set-Cookie") or []
            self.assertTrue(private_cookies)
            self.assertTrue(all("; Secure" not in value for value in private_cookies))
            self.assertIsNone(
                private_headers.get("Strict-Transport-Security")
            )
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=3)

    def test_public_templates_and_admin_origin_api_contracts(self) -> None:
        self.f.config.update(
            {
                "session_cookie": "coresome_session",
                "csrf_cookie": "coresome_csrf",
                "cookie_secure": False,
            }
        )
        server = CommercialHTTPServer(
            ("127.0.0.1", 0),
            Handler,
            {"service": self.f.service, "config": self.f.config},
        )
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        base = f"http://127.0.0.1:{server.server_address[1]}"

        admin_email = "owner@coresome.test"
        admin_password = "Owner-Test-Password-42!"
        setup = self.f.service.admin_mfa_begin(admin_email)
        self.f.service.admin_mfa_confirm(
            admin_email, totp_code(setup["secret"], time.time())
        )

        def opener_for(
            email: str, password: str, mfa_code: str = ""
        ) -> tuple[urllib.request.OpenerDirector, dict]:
            jar = http.cookiejar.CookieJar()
            opener = urllib.request.build_opener(
                urllib.request.HTTPCookieProcessor(jar)
            )
            request = urllib.request.Request(
                base + "/api/v1/auth/login",
                data=json.dumps(
                    {
                        "email": email,
                        "password": password,
                        "mfa_code": mfa_code,
                    }
                ).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with opener.open(request, timeout=5) as response:
                return opener, json.loads(response.read().decode("utf-8"))

        try:
            with urllib.request.urlopen(
                base + "/api/v1/public/templates", timeout=5
            ) as response:
                self.assertEqual(response.status, 200)
                public_catalog = json.loads(response.read().decode("utf-8"))
            self.assertIsNone(public_catalog["offer_id"])
            self.assertIsNone(public_catalog["gpu_count"])
            self.assertTrue(public_catalog["templates"])
            self.assertTrue(
                all(
                    isinstance(item["max_gpu_count"], int)
                    and item["max_gpu_count"] >= 1
                    and not item["compatible"]
                    for item in public_catalog["templates"]
                )
            )

            customer, _ = opener_for(
                "customer-a@coresome.test", "Customer-A-Password-42!"
            )
            with self.assertRaises(urllib.error.HTTPError) as denied:
                customer.open(base + "/api/v1/admin/overview", timeout=5)
            denied_body = json.loads(
                denied.exception.read().decode("utf-8")
            )
            self.assertEqual(denied.exception.code, 403)
            self.assertEqual(denied_body["error"], "ADMIN_REQUIRED")

            admin, login = opener_for(
                admin_email,
                admin_password,
                totp_code(setup["secret"], time.time() + 30),
            )
            self.assertEqual(
                login["user"]["admin_origin"],
                "https://100.119.169.43:8443",
            )
            with admin.open(base + "/api/v1/admin/overview", timeout=5) as response:
                self.assertEqual(response.status, 200)
                overview = json.loads(response.read().decode("utf-8"))
            self.assertIn("infrastructure", overview)

            with mock.patch.object(
                self.f.service,
                "public_offers",
                side_effect=RuntimeError("simulated backend failure"),
            ):
                with self.assertLogs("coresome.commercial", level="ERROR") as logs:
                    with self.assertRaises(urllib.error.HTTPError) as failed:
                        urllib.request.urlopen(
                            base + "/api/v1/public/offers", timeout=5
                        )
            failure_body = json.loads(failed.exception.read().decode("utf-8"))
            self.assertEqual(failed.exception.code, 500)
            self.assertEqual(failure_body["error"], "INTERNAL_ERROR")
            self.assertRegex(failure_body["request_id"], r"^[0-9a-f]{12}$")
            self.assertIn(
                f"request_id={failure_body['request_id']}",
                "\n".join(logs.output),
            )
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=3)

    def test_admin_standard_package_and_additional_storage_are_versioned(self) -> None:
        key = self._add_key(self.f.customer_auth)
        offer = self._offer()
        original = self._deploy(self.f.customer_auth, offer, key)
        updated = self.f.service.admin_update_standard_policy(
            self.f.admin_auth,
            {
                "vcpus_per_gpu": 10,
                "ram_ratio_to_nominal_vram": 1.0,
                "included_storage_gib_per_gpu": 20,
                "additional_storage_gib_month_usd": 0.06,
            },
        )
        self.assertEqual(updated["policy_version"], 2)
        self.assertEqual(updated["vcpus_per_gpu"], 10)
        self.assertEqual(self.f.infra.standard_policy["policy_version"], 2)
        quote = self.f.service.pricing_quote(
            offer["id"],
            "pytorch-cuda",
            gpu_count=1,
            storage_gb=40,
        )
        self.assertEqual(quote["configuration"]["vcpus"], 10)
        self.assertEqual(quote["configuration"]["memory_gib"], 24)
        self.assertEqual(quote["configuration"]["additional_storage_gib"], 20)
        self.assertEqual(quote["policy_version"], 2)
        additional = next(
            item
            for item in quote["components"]
            if item["id"] == "additional_storage"
        )
        self.assertEqual(additional["unit_rate_usd"], 0.06)
        self.assertAlmostEqual(
            additional["cost_per_30d_usd"], 1.20, places=6
        )
        unchanged = self.f.service.instance_detail(
            self.f.customer_auth, original["id"]
        )
        self.assertEqual(unchanged["pricing"]["policy_version"], 1)
        self.assertEqual(
            unchanged["pricing"]["configuration"]["vcpus"], 8
        )

    def test_admin_max_gpu_policy_controls_offers_quotes_and_constraints(self) -> None:
        update = self.f.service.admin_update_standard_policy(
            self.f.admin_auth,
            {
                "vcpus_per_gpu": 8,
                "ram_ratio_to_nominal_vram": 1.0,
                "included_storage_gib_per_gpu": 20,
                "additional_storage_gib_month_usd": 0.03,
                "min_vcpus_per_gpu": 2,
                "min_memory_gib_per_gpu": 8,
                "max_gpus_per_allocation": 2,
            },
        )
        self.assertEqual(update["max_gpus_per_allocation"], 2)
        offer = self.f.service.public_offers()["offers"][0]
        self.assertEqual(offer["max_gpu_count"], 2)
        with self.assertRaises(ServiceError) as quote_error:
            self.f.service.pricing_quote(
                offer["id"],
                "pytorch-cuda",
                gpu_count=3,
                storage_gb=60,
            )
        self.assertEqual(quote_error.exception.code, "INVALID_GPU_COUNT")
        with self.assertRaises(ServiceError) as constraint_error:
            self.f.service.configuration_constraints(
                offer["id"], "pytorch-cuda", 3
            )
        self.assertEqual(constraint_error.exception.code, "INVALID_GPU_COUNT")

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

    def test_authoritative_quote_itemizes_every_resource_consistently(self) -> None:
        offer = self._offer()
        base = self.f.service.pricing_quote(
            offer["id"],
            "pytorch-cuda",
            gpu_count=2,
            storage_gb=80,
        )
        components = {item["id"]: item for item in base["components"]}
        self.assertEqual(
            set(components),
            {
                "gpu",
                "cpu",
                "memory",
                "included_storage",
                "additional_storage",
            },
        )
        self.assertEqual(
            base["configuration"]["vcpus"], 16
        )
        self.assertEqual(base["configuration"]["memory_gib"], 48)
        self.assertEqual(base["configuration"]["included_storage_gib"], 40)
        self.assertEqual(base["configuration"]["additional_storage_gib"], 40)
        self.assertTrue(components["cpu"]["included"])
        self.assertTrue(components["memory"]["included"])
        self.assertTrue(components["included_storage"]["included"])
        self.assertEqual(
            components["additional_storage"]["rate_unit"], "GiB-month"
        )
        self.assertEqual(
            components["additional_storage"]["unit_rate_usd"], 0.03
        )
        self.assertEqual(base["units"]["hours_per_month"], 720)
        self.assertAlmostEqual(
            sum(item["cost_per_hour_usd"] for item in base["components"]),
            base["totals"]["per_hour_usd"],
            places=7,
        )
        self.assertAlmostEqual(
            base["totals"]["per_minute_usd"],
            base["totals"]["per_hour_usd"] / 60,
            places=7,
        )
        self.assertAlmostEqual(
            base["totals"]["per_30d_usd"],
            base["totals"]["per_hour_usd"] * 720,
            places=5,
        )

        more_gpu = self.f.service.pricing_quote(
            offer["id"],
            "pytorch-cuda",
            gpu_count=3,
            storage_gb=120,
        )
        more_storage = self.f.service.pricing_quote(
            offer["id"],
            "pytorch-cuda",
            gpu_count=2,
            storage_gb=100,
        )
        more_gpu_components = {
            item["id"]: item for item in more_gpu["components"]
        }
        self.assertAlmostEqual(
            more_gpu_components["gpu"]["cost_per_hour_usd"]
            - components["gpu"]["cost_per_hour_usd"],
            0.35,
            places=7,
        )
        self.assertEqual(more_gpu["configuration"]["vcpus"], 24)
        self.assertEqual(more_gpu["configuration"]["memory_gib"], 72)
        self.assertEqual(
            more_gpu["configuration"]["included_storage_gib"], 60
        )
        self.assertAlmostEqual(
            more_storage["totals"]["per_30d_usd"]
            - base["totals"]["per_30d_usd"],
            0.03 * 20,
            places=5,
        )
        with self.assertRaises(ServiceError) as raised:
            self.f.service.pricing_quote(
                offer["id"],
                "pytorch-cuda",
                gpu_count=2,
                storage_gb=39,
            )
        self.assertEqual(raised.exception.code, "INVALID_STORAGE")

    def test_owner_two_rtx_5080_quote_matches_authoritative_policy(self) -> None:
        from commercial.pricing import quote_snapshot, snapshot_from_pricing_row

        connection = self.f.service._connection()
        try:
            pricing = connection.execute(
                "SELECT * FROM pricing WHERE model = ?",
                ("NVIDIA GeForce RTX 5080",),
            ).fetchone()
            policy = self.f.service._standard_policy(connection)
            snapshot = snapshot_from_pricing_row(
                pricing,
                policy,
                now=1797580000.0,
                nominal_vram_mb=16303,
            )
        finally:
            connection.close()
        quote = quote_snapshot(snapshot, gpu_count=2, storage_gb=100)
        self.assertEqual(quote["configuration"]["vcpus"], 16)
        self.assertEqual(quote["configuration"]["memory_gib"], 32)
        self.assertEqual(quote["configuration"]["included_storage_gib"], 40)
        self.assertEqual(quote["configuration"]["additional_storage_gib"], 60)
        self.assertAlmostEqual(
            quote["totals"]["per_hour_usd"], 0.5425, places=6
        )
        self.assertAlmostEqual(
            quote["totals"]["per_minute_usd"],
            0.5425 / 60,
            places=7,
        )
        self.assertAlmostEqual(
            quote["totals"]["per_24h_usd"], 13.02, places=6
        )
        self.assertAlmostEqual(
            quote["totals"]["per_30d_usd"], 390.60, places=6
        )

    def test_price_change_after_quote_requires_explicit_confirmation(self) -> None:
        key = self._add_key(self.f.customer_auth)
        offer = self._offer()
        quote = self.f.service.pricing_quote(
            offer["id"],
            "pytorch-cuda",
            gpu_count=1,
            storage_gb=20,
        )
        payload = {
            "name": "price-change-test",
            "offer_id": offer["id"],
            "template_id": "pytorch-cuda",
            "gpu_count": 1,
            "storage_gb": 20,
            "ssh_key_id": key["id"],
            "expected_pricing_version": quote["pricing_version"],
            "expected_policy_version": quote["policy_version"],
            "expected_hourly_usd": quote["totals"]["per_hour_usd"],
        }
        self.f.service.admin_update_pricing(
            self.f.admin_auth,
            MODEL,
            {"gpu_hour_usd": 0.45},
        )
        with self.assertRaises(ServiceError) as raised:
            self.f.service.deploy_instance(
                self.f.customer_auth,
                payload,
                idempotency_key="price-change-key",
            )
        self.assertEqual(raised.exception.code, "PRICE_CHANGED")
        updated = raised.exception.details["updated_quote"]
        self.assertEqual(updated["pricing_version"], 3)
        self.assertGreater(
            updated["totals"]["per_hour_usd"],
            quote["totals"]["per_hour_usd"],
        )
        self.assertEqual(
            [call for call in self.f.infra.calls if call[0] == "create"],
            [],
        )
        payload.update(
            {
                "expected_pricing_version": updated["pricing_version"],
                "expected_policy_version": updated["policy_version"],
                "expected_hourly_usd": updated["totals"]["per_hour_usd"],
                "confirm_price_change": True,
            }
        )
        deployed = self.f.service.deploy_instance(
            self.f.customer_auth,
            payload,
            idempotency_key="price-change-key",
        )
        self.assertAlmostEqual(
            deployed["hourly_estimate_usd"],
            updated["totals"]["per_hour_usd"],
            places=6,
        )
        self.assertEqual(deployed["pricing"]["pricing_version"], 3)
        self.f.service.admin_update_pricing(
            self.f.admin_auth,
            MODEL,
            {"gpu_hour_usd": 0.50},
        )
        unchanged = self.f.service.instance_detail(
            self.f.customer_auth, deployed["id"]
        )
        self.assertEqual(
            unchanged["hourly_estimate_usd"],
            deployed["hourly_estimate_usd"],
        )
        self.assertEqual(unchanged["pricing"]["pricing_version"], 3)

    def test_stopped_storage_only_billing_and_gpu_charges_stop(self) -> None:
        key = self._add_key(self.f.customer_auth)
        offer = self._offer()
        deployed = self._deploy(
            self.f.customer_auth, offer, key, storage_gb=60
        )
        infra_id = next(iter(self.f.infra.instances))
        self.f.infra.make_ready(infra_id, gpu_seconds=3600)
        self.f.service.instance_detail(self.f.customer_auth, deployed["id"])

        now = time.time()
        instance = self.f.infra.instances[infra_id]
        stop_time = now - 300
        interval = self.f.infra.intervals[0]
        interval["stopped_at"] = stop_time
        interval["billable_seconds"] = stop_time - interval["started_at"]
        interval["billable_gpu_seconds"] = (
            interval["billable_seconds"] * interval["gpu_count"]
        )
        instance["status"] = "STOPPED"
        instance["stopped_at"] = self.f.service._iso(stop_time)
        connection = self.f.service._connection()
        try:
            connection.execute(
                "UPDATE deployments SET status = 'STOPPED' WHERE id = ?",
                (deployed["id"],),
            )
        finally:
            connection.close()
        summary = self.f.service.billing_summary(self.f.customer_auth)
        kinds = {item["charge_kind"]: item for item in summary["usage"]}
        self.assertIn("COMPUTE_RUNNING", kinds)
        self.assertIn("STOPPED_STORAGE", kinds)
        self.assertIn("STORAGE", kinds)
        self.assertNotIn("STOPPED_RESERVATION", kinds)
        self.assertTrue(kinds["STOPPED_STORAGE"]["open"])
        self.assertFalse(kinds["STORAGE"]["open"])
        self.assertAlmostEqual(
            kinds["STOPPED_STORAGE"]["cost_usd"], 0.000208, places=6
        )
        self.assertGreater(summary["open_usage_usd"], 0)
        self.assertAlmostEqual(
            summary["current_spending_rate_usd"], 0.0025, places=6
        )
        self.assertLess(summary["current_spending_rate_usd"], 0.35)
        self.assertIsNotNone(summary["estimated_remaining_seconds"])
        self.assertTrue(
            any(
                entry["entry_type"] == "GPU_USAGE"
                and entry["amount_usd"] < 0
                for entry in summary["real"]["transactions"]
            )
        )

        restart_time = time.time()
        instance["status"] = "READY"
        connection = self.f.service._connection()
        try:
            connection.execute(
                "UPDATE deployments SET status = 'READY' WHERE id = ?",
                (deployed["id"],),
            )
        finally:
            connection.close()
        self.f.infra.intervals.append(
            {
                "id": "use-restarted",
                "instance_id": infra_id,
                "started_at": restart_time,
                "stopped_at": None,
                "billable_seconds": 0,
                "billable_gpu_seconds": 0,
                "gpu_count": instance["gpu_count"],
                "gpu_models": [MODEL] * instance["gpu_count"],
                "vcpus": instance["vcpus"],
                "memory_mb": instance["memory_mb"],
                "disk_gb": instance["disk_gb"],
                "storage_bytes": instance["storage_bytes"],
                "reason": None,
            }
        )
        restarted = self.f.service.billing_summary(self.f.customer_auth)
        stopped_row = next(
            item
            for item in restarted["usage"]
            if item["charge_kind"] == "STOPPED_STORAGE"
        )
        self.assertFalse(stopped_row["open"])
        self.assertTrue(
            any(
                "stopped storage" in entry["description"].lower()
                for entry in restarted["real"]["transactions"]
            )
        )
        final = self.f.service.billing_summary(self.f.customer_auth)
        storage_row = max(
            (
            item
            for item in final["usage"]
            if item["charge_kind"] == "STORAGE"
            ),
            key=lambda item: item["started_at"],
        )
        self.assertTrue(storage_row["open"])

    def test_stopped_restart_availability_checks_cpu_and_ram(self) -> None:
        key = self._add_key(self.f.customer_auth)
        offer = self._offer()
        deployed = self._deploy(
            self.f.customer_auth, offer, key, storage_gb=20
        )
        infra_id = next(iter(self.f.infra.instances))
        self.f.infra.make_ready(infra_id, gpu_seconds=30)
        instance = self.f.infra.instances[infra_id]
        instance["status"] = "STOPPED"
        connection = self.f.service._connection()
        try:
            connection.execute(
                "UPDATE deployments SET status = 'STOPPED' WHERE id = ?",
                (deployed["id"],),
            )
        finally:
            connection.close()
        host = self.f.infra.overview_data["hosts"][0]
        host["usable_vcpus"] = 40
        host["usable_memory_mb"] = 30_000
        detail = self.f.service.instance_detail(
            self.f.customer_auth, deployed["id"]
        )
        availability = detail["restart_availability"]
        self.assertFalse(availability["compatible"])
        self.assertGreaterEqual(
            availability["available_compatible_gpu_count"], 1
        )
        self.assertEqual(availability["required_vcpus"], 8)
        self.assertEqual(availability["required_memory_mb"], 24_576)
        self.assertLess(availability["available_memory_mb"], 24_576)
        self.assertIn("cannot restore the retained 8 vCPU / 24 GiB RAM", availability["message"])

    def test_persisting_stopped_storage_preserves_only_file_sessions(self) -> None:
        key = self._add_key(self.f.customer_auth)
        deployed = self._deploy(
            self.f.customer_auth, self._offer(), key, storage_gb=20
        )
        connection = self.f.service._connection()
        try:
            user_id = connection.execute(
                "SELECT id FROM users WHERE email = ?",
                ("customer-a@coresome.test",),
            ).fetchone()[0]
            session_hash = connection.execute(
                "SELECT token_hash FROM sessions WHERE user_id = ? LIMIT 1",
                (user_id,),
            ).fetchone()[0]
            now = time.time()
            for tool in ("files", "terminal"):
                connection.execute(
                    """
                    INSERT INTO workspace_sessions(
                        id, user_id, session_hash, deployment_id, tool,
                        state, created_at, expires_at
                    ) VALUES (?, ?, ?, ?, ?, 'ACTIVE', ?, ?)
                    """,
                    (
                        f"ws-test-{tool}",
                        user_id,
                        session_hash,
                        deployed["id"],
                        tool,
                        now,
                        now + 3600,
                    ),
                )
            connection.execute(
                "UPDATE deployments SET status = 'STOPPED' WHERE id = ?",
                (deployed["id"],),
            )
            row = connection.execute(
                "SELECT * FROM deployments WHERE id = ?",
                (deployed["id"],),
            ).fetchone()
            with self.f.service.database.transaction(connection):
                self.f.service._persist_live_status(
                    connection,
                    row,
                    {"status": "STOPPED"},
                    now,
                )
            states = dict(
                connection.execute(
                    "SELECT tool, state FROM workspace_sessions WHERE deployment_id = ?",
                    (deployed["id"],),
                ).fetchall()
            )
            self.assertEqual(states, {"files": "ACTIVE", "terminal": "REVOKED"})
            with self.f.service.database.transaction(connection):
                self.f.service._persist_live_status(
                    connection,
                    row,
                    {"status": "STARTING"},
                    now + 1,
                )
            files_state = connection.execute(
                "SELECT state FROM workspace_sessions WHERE id = 'ws-test-files'"
            ).fetchone()[0]
            self.assertEqual(files_state, "REVOKED")
        finally:
            connection.close()


class SupportSystemTests(unittest.TestCase):
    def setUp(self) -> None:
        self.f = CommercialFixture()

    def tearDown(self) -> None:
        self.f.close()

    def _ticket(self, **overrides) -> dict:
        payload = {
            "subject": "Deployment did not start",
            "category": "deployment_issue",
            "description": "The browser workspace stayed in provisioning for five minutes.",
        }
        payload.update(overrides)
        return self.f.service.create_support_ticket(
            self.f.customer_auth, payload
        )

    def test_beta_feedback_is_private_filterable_and_does_not_attach_an_instance(self) -> None:
        ordinary = self._ticket(category="general_inquiry")
        feedback = self._ticket(feedback_context="deployment", deployment_id="outside-account")
        self.assertEqual(feedback["subject"], "Founding Beta feedback · Deployment")
        self.assertIsNone(feedback["deployment"])
        queue = self.f.service.list_admin_support_tickets(
            self.f.admin_auth, category="beta_feedback",
        )
        self.assertEqual([ticket["id"] for ticket in queue["tickets"]], [feedback["id"]])
        self.assertNotEqual(ordinary["id"], feedback["id"])
        self.assertEqual(self.f.service.list_support_tickets(self.f.other_auth)["tickets"], [])
        with self.assertRaises(ServiceError) as raised:
            self._ticket(feedback_context="outside-account")
        self.assertEqual(raised.exception.code, "INVALID_INPUT")

    def test_ticket_association_and_cross_account_access_are_enforced(self) -> None:
        key = self.f.service.add_ssh_key(
            self.f.customer_auth,
            {"name": "laptop", "public_key": SSH_KEY},
        )
        offer = self.f.service.public_offers({"min_gpus": "3"})["offers"][0]
        quote = self.f.service.pricing_quote(
            offer["id"], "pytorch-cuda", gpu_count=1, storage_gb=20
        )
        deployment = self.f.service.deploy_instance(
            self.f.customer_auth,
            {
                "name": "support-owned-instance",
                "offer_id": offer["id"],
                "template_id": "pytorch-cuda",
                "gpu_count": 1,
                "storage_gb": 20,
                "ssh_key_id": key["id"],
                "expected_pricing_version": quote["pricing_version"],
                "expected_policy_version": quote["policy_version"],
                "expected_hourly_usd": quote["totals"]["per_hour_usd"],
            },
            idempotency_key="support-deploy-1",
        )
        ticket = self._ticket(deployment_id=deployment["id"])
        self.assertEqual(ticket["status"], "OPEN")
        self.assertEqual(ticket["deployment"]["id"], deployment["id"])
        self.assertEqual(ticket["message_count"], 1)
        self.assertEqual(ticket["messages"][0]["body"], ticket["description"])

        self.assertEqual(
            self.f.service.list_support_tickets(self.f.other_auth)["tickets"],
            [],
        )
        with self.assertRaises(ServiceError) as raised:
            self.f.service.get_support_ticket(self.f.other_auth, ticket["id"])
        self.assertEqual(raised.exception.status, 404)
        self.assertEqual(raised.exception.code, "TICKET_NOT_FOUND")
        with self.assertRaises(ServiceError) as raised:
            self.f.service.reply_to_support_ticket(
                self.f.other_auth, ticket["id"], {"body": "Let me in"}
            )
        self.assertEqual(raised.exception.code, "TICKET_NOT_FOUND")
        with self.assertRaises(ServiceError) as raised:
            self._ticket_for(
                self.f.other_auth, deployment_id=deployment["id"]
            )
        self.assertEqual(raised.exception.code, "INSTANCE_NOT_FOUND")
        with self.assertRaises(ServiceError) as raised:
            self.f.service.list_admin_support_tickets(self.f.customer_auth)
        self.assertEqual(raised.exception.code, "ADMIN_REQUIRED")

    def _ticket_for(self, auth: dict, **overrides) -> dict:
        payload = {
            "subject": "Cannot access owned resource",
            "category": "technical_issue",
            "description": "The requested resource is not owned by this account.",
        }
        payload.update(overrides)
        return self.f.service.create_support_ticket(auth, payload)

    def test_admin_reply_unread_reopen_resolve_and_close_lifecycle(self) -> None:
        ticket = self._ticket()
        self.assertEqual(
            self.f.service.support_notifications(self.f.customer_auth)[
                "unread_count"
            ],
            0,
        )
        inbox = self.f.service.list_admin_support_tickets(self.f.admin_auth)
        self.assertEqual(inbox["tickets"][0]["id"], ticket["id"])
        self.assertTrue(inbox["tickets"][0]["unread"])
        self.assertEqual(
            self.f.service.admin_overview(self.f.admin_auth)["support"][
                "unread_tickets"
            ],
            1,
        )

        admin_detail = self.f.service.get_admin_support_ticket(
            self.f.admin_auth, ticket["id"]
        )
        self.assertFalse(admin_detail["unread"])
        replied = self.f.service.admin_reply_support_ticket(
            self.f.admin_auth,
            ticket["id"],
            {"body": "We are checking the scheduler record now."},
        )
        self.assertEqual(replied["status"], "WAITING_FOR_CUSTOMER")
        notifications = self.f.service.support_notifications(self.f.customer_auth)
        self.assertEqual(notifications["unread_count"], 1)
        self.assertEqual(notifications["items"][0]["id"], ticket["id"])
        overview = self.f.service.account_overview(self.f.customer_auth)
        self.assertEqual(overview["summary"]["support_unread_count"], 1)
        self.assertTrue(
            any(item["title"] == "Support replied" for item in overview["notifications"])
        )

        detail = self.f.service.get_support_ticket(
            self.f.customer_auth, ticket["id"]
        )
        self.assertFalse(detail["unread"])
        self.assertEqual(
            self.f.service.support_notifications(self.f.customer_auth)[
                "unread_count"
            ],
            0,
        )
        self.f.service.reply_to_support_ticket(
            self.f.customer_auth,
            ticket["id"],
            {"body": "The instance is still showing the same error."},
        )
        self.assertEqual(
            self.f.service.get_admin_support_ticket(
                self.f.admin_auth, ticket["id"]
            )["status"],
            "WAITING_FOR_SUPPORT",
        )
        with self.assertRaises(ServiceError) as raised:
            self.f.service.close_support_ticket(
                self.f.customer_auth, ticket["id"]
            )
        self.assertEqual(raised.exception.code, "TICKET_NOT_RESOLVED")
        self.f.service.admin_update_support_ticket(
            self.f.admin_auth, ticket["id"], {"status": "RESOLVED"}
        )
        closed = self.f.service.close_support_ticket(
            self.f.customer_auth, ticket["id"]
        )
        self.assertEqual(closed["status"], "CLOSED")
        self.assertEqual(closed["messages"][-1]["author_role"], "system")
        with self.assertRaises(ServiceError) as raised:
            self.f.service.reply_to_support_ticket(
                self.f.customer_auth,
                ticket["id"],
                {"body": "This should not be accepted after closure."},
            )
        self.assertEqual(raised.exception.code, "TICKET_CLOSED")

    def test_admin_filters_assignment_and_content_validation(self) -> None:
        first = self._ticket(category="technical_issue")
        second = self._ticket(
            subject="Question about simulated storage",
            category="billing",
            description="Please explain the additional SSD monthly rate.",
        )
        listed = self.f.service.list_admin_support_tickets(
            self.f.admin_auth,
            category="billing",
            date_from="2000-01-01",
            date_to="2100-01-01",
        )
        self.assertEqual(listed["total"], 1)
        self.assertEqual(listed["tickets"][0]["id"], second["id"])
        future = self.f.service.list_admin_support_tickets(
            self.f.admin_auth, date_from="2100-01-01"
        )
        self.assertEqual(future["total"], 0)
        assigned = self.f.service.admin_update_support_ticket(
            self.f.admin_auth,
            first["id"],
            {"assigned_to_user_id": self.f.admin["id"], "status": "WAITING_FOR_SUPPORT"},
        )
        self.assertEqual(assigned["assigned_to"]["id"], self.f.admin["id"])
        self.assertEqual(assigned["status"], "WAITING_FOR_SUPPORT")
        with self.assertRaises(ServiceError) as raised:
            self.f.service.admin_update_support_ticket(
                self.f.admin_auth,
                first["id"],
                {"assigned_to_user_id": self.f.other["id"]},
            )
        self.assertEqual(raised.exception.code, "INVALID_ASSIGNEE")
        with self.assertRaises(ServiceError) as raised:
            self._ticket(
                description="-----BEGIN OPENSSH PRIVATE KEY-----\nsecret-material"
            )
        self.assertEqual(raised.exception.code, "SECRET_CONTENT_REJECTED")
        with self.assertRaises(ServiceError) as raised:
            self._ticket(category="not-a-category")
        self.assertEqual(raised.exception.code, "INVALID_CATEGORY")
        with self.assertRaises(ServiceError) as raised:
            self._ticket(description="short")
        self.assertEqual(raised.exception.code, "INVALID_INPUT")

    def test_ticket_creation_is_rate_limited(self) -> None:
        for index in range(5):
            self._ticket(subject=f"Support request {index + 1}")
        with self.assertRaises(ServiceError) as raised:
            self._ticket(subject="Support request over limit")
        self.assertEqual(raised.exception.status, 429)
        self.assertEqual(raised.exception.code, "SUPPORT_RATE_LIMITED")
        self.assertGreaterEqual(raised.exception.details["retry_after_s"], 1)


if __name__ == "__main__":
    unittest.main()
