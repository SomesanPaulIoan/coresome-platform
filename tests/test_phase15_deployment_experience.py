from __future__ import annotations

import concurrent.futures
import http.cookiejar
import json
import queue
import threading
import time
import unittest
import urllib.error
import urllib.request
import uuid
from unittest.mock import patch

from commercial.server import CommercialHTTPServer, Handler
from commercial.service import ServiceError
from tests.test_commercial_platform import CommercialFixture


class Phase15DeploymentExperienceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.fixture = CommercialFixture()

    def tearDown(self) -> None:
        self.fixture.close()

    def _offer_id(self) -> str:
        offers = self.fixture.service.public_offers()["offers"]
        return next(offer["id"] for offer in offers if offer["deployable"])

    def _quote(self, template_id: str, gpu_count: int = 1) -> dict:
        return self.fixture.service.pricing_quote(
            self._offer_id(),
            template_id,
            gpu_count=gpu_count,
            storage_gb=20 * gpu_count,
        )

    def _deploy_with_automatic_name(
        self,
        auth: dict,
        token: str,
        name: str,
        template_id: str = "pytorch-cuda",
    ) -> dict:
        quote = self._quote(template_id)
        return self.fixture.service.deploy_instance(
            auth,
            {
                "name": name,
                "name_source": "automatic",
                "name_reservation_token": token,
                "offer_id": self._offer_id(),
                "template_id": template_id,
                "gpu_count": 1,
                "storage_gb": 20,
                "ssh_key_id": "",
                "expected_pricing_version": quote["pricing_version"],
                "expected_policy_version": quote["policy_version"],
                "expected_hourly_usd": quote["totals"]["per_hour_usd"],
                "env": {},
            },
            idempotency_key=f"phase15-{uuid.uuid4()}",
        )

    def test_automatic_names_are_real_sequential_account_scoped_and_deployable(self) -> None:
        service = self.fixture.service
        first = service.allocate_instance_name(
            self.fixture.customer_auth, {"template_id": "pytorch-cuda"}
        )
        second = service.allocate_instance_name(
            self.fixture.customer_auth, {"template_id": "pytorch-cuda"}
        )
        other = service.allocate_instance_name(
            self.fixture.other_auth, {"template_id": "pytorch-cuda"}
        )
        self.assertEqual(first["name"], "pytorch-1")
        self.assertEqual(second["name"], "pytorch-2")
        self.assertEqual(other["name"], "pytorch-1")
        self.assertTrue(first["reservation_token"])

        deployed = self._deploy_with_automatic_name(
            self.fixture.customer_auth, first["reservation_token"], first["name"]
        )
        self.assertEqual(deployed["name"], "pytorch-1")

        # A token from another account cannot be consumed or reveal that name.
        foreign_deployment = self._deploy_with_automatic_name(
            self.fixture.other_auth, first["reservation_token"], "pytorch-1"
        )
        self.assertEqual(foreign_deployment["name"], "pytorch-2")

        # A custom name remains customer-editable and is not rewritten by the
        # automatic suffix allocator.
        custom_quote = self._quote("pytorch-cuda")
        custom = service.deploy_instance(
            self.fixture.customer_auth,
            {
                "name": "My research run",
                "name_source": "custom",
                "offer_id": self._offer_id(),
                "template_id": "pytorch-cuda",
                "gpu_count": 1,
                "storage_gb": 20,
                "ssh_key_id": "",
                "expected_pricing_version": custom_quote["pricing_version"],
                "expected_policy_version": custom_quote["policy_version"],
                "expected_hourly_usd": custom_quote["totals"]["per_hour_usd"],
                "env": {},
            },
            idempotency_key=f"phase15-custom-{uuid.uuid4()}",
        )
        self.assertEqual(custom["name"], "My research run")

    def test_concurrent_name_allocation_never_duplicates_suffixes(self) -> None:
        def allocate() -> str:
            return self.fixture.service.allocate_instance_name(
                self.fixture.customer_auth, {"template_id": "jupyterlab"}
            )["name"]

        with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
            names = list(pool.map(lambda _item: allocate(), range(6)))
        self.assertEqual(len(set(names)), 6)
        self.assertEqual(
            sorted(names, key=lambda value: int(value.rsplit("-", 1)[1])),
            [f"jupyterlab-{index}" for index in range(1, 7)],
        )

    def test_capacity_exhaustion_is_distinct_from_compatibility(self) -> None:
        service = self.fixture.service
        model_id = "vllm-qwen3-14b-awq"
        offer_id = self._offer_id()
        self.fixture.infra.overview_data["hosts"][0]["model_cache"] = {
            "entries": [{"cache_id": "qwen3-14b-awq", "state": "ready"}]
        }
        for gpu in self.fixture.infra.overview_data["gpus"]:
            gpu["state"] = "RENTED"
        models = {item["id"]: item for item in service.public_models()["models"]}
        target = models[model_id]
        self.assertTrue(target["compatible"])
        self.assertFalse(target["deployable"])
        self.assertEqual(target["compatibility_status"], "temporarily_unavailable")
        self.assertIn("temporarily out of capacity", target["disabled_reason"].lower())
        self.assertTrue(target["configurations"])
        self.assertTrue(
            all(configuration["available"] is False for configuration in target["configurations"])
        )
        self.assertTrue(
            all(
                "temporarily out of capacity"
                in configuration["availability_reason"].lower()
                for configuration in target["configurations"]
            )
        )

        templates = {
            item["id"]: item
            for item in service.public_templates(
                self.fixture.customer_auth, offer_id=offer_id, gpu_count=1
            )["templates"]
        }
        template = templates["ubuntu-cuda"]
        self.assertTrue(template["compatible"])
        self.assertFalse(template["available"])
        self.assertEqual(template["compatibility_status"], "temporarily_unavailable")
        self.assertIn("temporarily out of capacity", template["disabled_reason"].lower())

    def test_exact_qualified_configuration_overrides_stale_catalog_pending_flag(self) -> None:
        service = self.fixture.service
        host = self.fixture.infra.overview_data["hosts"][0]
        host["model_cache"] = {
            "budget_bytes": 200 * 1024**3,
            "used_bytes": 10 * 1024**3,
            "free_bytes": 190 * 1024**3,
            "entries": [{"cache_id": "qwen3-14b-awq", "state": "ready"}],
        }
        connection = service._connection()
        try:
            connection.execute(
                "UPDATE model_catalog SET qualification_state = 'pending' "
                "WHERE id = 'vllm-qwen3-14b-awq'"
            )
        finally:
            connection.close()
        target = next(
            item
            for item in service.public_models()["models"]
            if item["id"] == "vllm-qwen3-14b-awq"
        )
        self.assertTrue(target["compatible"])
        self.assertTrue(target["deployable"])
        self.assertEqual(target["compatibility_status"], "available")
        self.assertEqual(target["qualification_state"], "qualified")
        self.assertNotEqual(target["disabled_reason"].lower(), "pending")
        selected = next(item for item in target["configurations"] if item["recommended"])
        quote_options = {
            "gpu_count": selected["gpu_count"],
            "storage_gb": selected["included_storage_gib"],
            "model_configuration_id": selected["configuration_id"],
        }
        quote = service.pricing_quote(selected["offer_id"], selected["template_id"], **quote_options)
        self.assertEqual(quote["model_configuration_id"], selected["configuration_id"])
        deployed = service.deploy_instance(
            self.fixture.customer_auth,
            {
                **quote_options,
                "name": "exact-model",
                "offer_id": selected["offer_id"],
                "template_id": selected["template_id"],
                "model_id": target["id"],
                "ssh_key_id": "",
                "expected_pricing_version": quote["pricing_version"],
                "expected_policy_version": quote["policy_version"],
                "expected_hourly_usd": quote["totals"]["per_hour_usd"],
            },
            idempotency_key="qualified-model-pending-metadata",
        )
        self.assertEqual(deployed["template_id"], selected["template_id"])
        host["model_cache"]["entries"] = []
        with self.assertRaises(ServiceError) as missing:
            service.pricing_quote(selected["offer_id"], selected["template_id"], **quote_options)
        self.assertEqual(missing.exception.code, "MODEL_NOT_CACHED")
        host["model_cache"]["entries"] = [{"cache_id": "qwen3-14b-awq", "state": "ready"}]
        connection = service._connection()
        try:
            connection.execute(
                "UPDATE model_catalog SET qualification_state = 'disabled' WHERE id = ?",
                (target["id"],),
            )
        finally:
            connection.close()
        disabled = next(item for item in service.public_models()["models"] if item["id"] == target["id"])
        self.assertFalse(disabled["deployable"])
        self.assertEqual(disabled["configurations"], [])
        with self.assertRaises(ServiceError) as unavailable:
            service.pricing_quote(selected["offer_id"], selected["template_id"], **quote_options)
        self.assertEqual(unavailable.exception.code, "MODEL_CONFIGURATION_UNAVAILABLE")

    def test_catalog_only_exposes_persisted_exact_configurations(self) -> None:
        service = self.fixture.service
        connection = service._connection()
        try:
            persisted = {
                str(row["id"]): dict(row)
                for row in connection.execute(
                    """
                    SELECT c.*
                    FROM model_configurations c
                    JOIN model_catalog m ON m.id = c.model_id
                    JOIN templates t ON t.id = c.template_id
                    WHERE c.active = 1 AND c.qualification_state = 'qualified'
                      AND m.active = 1 AND t.active = 1
                      AND c.host_id = 'rig2'
                    """
                ).fetchall()
            }
        finally:
            connection.close()
        # The fixture has four commercially qualified RTX 4090s on Rig 2.
        # Five-GPU rows are real qualification evidence on another scope, but
        # must not be projected onto a host that cannot provide five devices.
        expected = {
            config_id
            for config_id, row in persisted.items()
            if int(row["gpu_count"]) <= 4
        }
        actual: dict[str, dict] = {}
        for model in service.public_models()["models"]:
            for configuration in model["configurations"]:
                config_id = str(configuration.get("configuration_id") or "")
                if config_id:
                    actual[config_id] = configuration
        self.assertEqual(set(actual), expected)
        for config_id, configuration in actual.items():
            source = persisted[config_id]
            self.assertEqual(configuration["gpu_count"], source["gpu_count"])
            self.assertEqual(configuration["gpu_model"], source["gpu_model"])
            self.assertEqual(configuration["parallelism"], source["parallelism"])
            self.assertEqual(
                configuration["parallel_size"], source["parallel_size"]
            )

        # Models without exact configuration evidence remain not qualified,
        # even when catalog metadata describes their memory requirement.
        pending = next(
            model
            for model in service.public_models()["models"]
            if model["id"] == "vllm-mistral-small-3.2-24b"
        )
        self.assertFalse(pending["compatible"])
        self.assertFalse(pending["deployable"])
        self.assertEqual(pending["configurations"], [])
        self.assertIn("qualification", pending["disabled_reason"].lower())

    def test_model_compatibility_matrix_explains_counts_and_alternatives(self) -> None:
        service = self.fixture.service
        self.fixture.infra.overview_data["hosts"][0]["model_cache"] = {
            "entries": [{"cache_id": "qwen3-14b-awq", "state": "ready"}]
        }
        with patch.object(service, "_overview", wraps=service._overview) as overview:
            matrix = service.public_model_compatibility("vllm-qwen3-14b-awq")
        self.assertEqual(overview.call_count, 1)
        self.assertTrue(matrix["aggregate_vram_is_not_unified"])
        by_count = {
            item["gpu_count"]: item for item in matrix["combinations"]
        }
        self.assertEqual(by_count[1]["compatibility_status"], "available")
        self.assertEqual(by_count[3]["compatibility_status"], "available")
        self.assertEqual(by_count[2]["compatibility_status"], "not_qualified")
        self.assertEqual(by_count[4]["compatibility_status"], "not_qualified")
        self.assertIn("Available with", by_count[2]["recommendation"])
        self.assertIn("exact model", by_count[2]["reason"].lower())

    def test_model_recommends_smallest_available_configuration(self) -> None:
        service = self.fixture.service
        self.fixture.infra.overview_data["hosts"][0]["model_cache"] = {
            "entries": [{"cache_id": "qwen3-14b-awq", "state": "ready"}]
        }
        model = next(
            item for item in service.public_models()["models"]
            if item["id"] == "vllm-qwen3-14b-awq"
        )
        self.assertEqual(
            [item["gpu_count"] for item in model["configurations"] if item["recommended"]],
            [1],
        )
        self.assertTrue(any(item["available"] and item["gpu_count"] == 3 for item in model["configurations"]))
        selected = next(item for item in model["configurations"] if item["recommended"])
        connection = service._connection()
        try:
            connection.execute(
                "UPDATE template_qualifications SET min_vcpus = 9 WHERE template_id = ? AND host_id = 'rig2'",
                (selected["template_id"],),
            )
        finally:
            connection.close()
        with self.assertRaises(ServiceError) as resource_floor:
            service.pricing_quote(
                selected["offer_id"], selected["template_id"], gpu_count=selected["gpu_count"],
                storage_gb=selected["included_storage_gib"],
                model_configuration_id=selected["configuration_id"],
            )
        self.assertIn("requires at least 9 vCPU", str(resource_floor.exception))

        insufficient = service.public_model_compatibility(
            "vllm-mistral-small-3.2-24b"
        )
        self.assertTrue(insufficient["combinations"])
        for combination in insufficient["combinations"]:
            if combination["gpu_count"] == 1:
                self.assertEqual(combination["compatibility_status"], "incompatible")
                self.assertIn("single-GPU deployment", combination["reason"])
            else:
                self.assertEqual(combination["compatibility_status"], "not_qualified")

    def test_lifecycle_events_are_account_scoped_ordered_and_capacity_bounded(self) -> None:
        service = self.fixture.service
        allocation = service.allocate_instance_name(
            self.fixture.customer_auth, {"template_id": "pytorch-cuda"}
        )
        deployed = self._deploy_with_automatic_name(
            self.fixture.customer_auth,
            allocation["reservation_token"],
            allocation["name"],
        )
        connection = service._connection()
        try:
            infra_instance_id = connection.execute(
                "SELECT infra_instance_id FROM deployments WHERE id = ?",
                (deployed["id"],),
            ).fetchone()["infra_instance_id"]
        finally:
            connection.close()
        customer_subscription, snapshot = service.subscribe_lifecycle(
            self.fixture.customer_auth
        )
        other_subscription, _other_snapshot = service.subscribe_lifecycle(
            self.fixture.other_auth
        )
        try:
            self.assertEqual(snapshot["instances"][0]["id"], deployed["id"])
            self.fixture.infra.make_ready(str(infra_instance_id))
            transition_started = time.perf_counter()
            service.lifecycle_tick()
            event = customer_subscription.events.get(timeout=2)
            propagation_seconds = time.perf_counter() - transition_started
            self.assertEqual(event["deployment_id"], deployed["id"])
            self.assertEqual(event["status"], "READY")
            self.assertGreater(event["event_id"], 0)
            self.assertLess(propagation_seconds, 1.0)
            self.assertNotIn("host_id", event)
            with self.assertRaises(queue.Empty):
                other_subscription.events.get_nowait()

            # Two streams per account are allowed; a third is rejected before
            # consuming a server request thread indefinitely.
            second, _ = service.subscribe_lifecycle(self.fixture.other_auth)
            try:
                with self.assertRaises(ServiceError) as raised:
                    service.subscribe_lifecycle(self.fixture.other_auth)
                self.assertEqual(raised.exception.status, 429)
            finally:
                service.lifecycle_hub.unsubscribe(second)
        finally:
            service.lifecycle_hub.unsubscribe(customer_subscription)
            service.lifecycle_hub.unsubscribe(other_subscription)

    def test_http_naming_and_authenticated_sse_snapshot_contracts(self) -> None:
        self.fixture.config["cookie_secure"] = False
        server = CommercialHTTPServer(
            ("127.0.0.1", 0),
            Handler,
            {"service": self.fixture.service, "config": self.fixture.config},
        )
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        base = f"http://127.0.0.1:{server.server_address[1]}"
        jar = http.cookiejar.CookieJar()
        opener = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(jar)
        )
        try:
            login = urllib.request.Request(
                base + "/api/v1/auth/login",
                data=json.dumps(
                    {
                        "email": "customer-a@coresome.test",
                        "password": "Customer-A-Password-42!",
                    }
                ).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with opener.open(login, timeout=5) as response:
                self.assertEqual(response.status, 200)
                cookies = response.headers
                self.assertTrue(cookies.get("Set-Cookie"))
            csrf = next(
                cookie.value for cookie in jar if cookie.name == "coresome_csrf"
            )
            allocation = urllib.request.Request(
                base + "/api/v1/instance-names",
                data=json.dumps({"template_id": "pytorch-cuda"}).encode("utf-8"),
                headers={
                    "Content-Type": "application/json",
                    "X-CSRF-Token": csrf,
                },
                method="POST",
            )
            with opener.open(allocation, timeout=5) as response:
                self.assertEqual(response.status, 201)
                payload = json.loads(response.read().decode("utf-8"))
            self.assertEqual(payload["name"], "pytorch-1")

            with opener.open(
                base + "/api/v1/instances/events", timeout=5
            ) as response:
                self.assertIn("text/event-stream", response.headers["Content-Type"])
                lines: list[str] = []
                while True:
                    line = response.readline().decode("utf-8").rstrip("\r\n")
                    if not line:
                        break
                    lines.append(line)
                self.assertIn("event: snapshot", lines)
                snapshot = json.loads(
                    next(line for line in lines if line.startswith("data: "))[6:]
                )
                self.assertEqual(snapshot["instances"], [])
                self.assertIn("event_cursor", snapshot)

            with self.assertRaises(urllib.error.HTTPError) as raised:
                urllib.request.urlopen(
                    base + "/api/v1/instances/events", timeout=5
                )
            self.assertEqual(raised.exception.code, 401)
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=3)


if __name__ == "__main__":
    unittest.main()
