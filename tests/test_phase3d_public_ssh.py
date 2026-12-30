from __future__ import annotations

import base64
import hashlib
import tempfile
import time
import unittest
import uuid
from pathlib import Path
from unittest import mock

from commercial.security import ssh_fingerprint
from commercial.service import ServiceError
from gateway.public_ssh import PublicSshBroker
from gateway.store import GatewayStore
from tests.test_commercial_platform import CommercialFixture


ROOT = Path(__file__).resolve().parents[1]


def public_key(seed: bytes, comment: str = "test@coresome") -> tuple[str, str, str]:
    blob = base64.b64encode(seed * 51).decode("ascii")
    value = f"ssh-ed25519 {blob} {comment}"
    return value, "ssh-ed25519", blob


class PublicSshStartupTests(unittest.TestCase):
    def test_listener_waits_for_matching_firewall_without_gaining_privileges(self):
        units = ROOT / "systemd"
        listener = (units / "coresome-public-ssh.service").read_text().splitlines()
        ports = {line.split(":")[-1] for line in listener if line.startswith("SocketBindAllow=")}
        self.assertEqual(len(ports), 1)
        dependency = f"coresome-public-ssh-firewall@{ports.pop()}.service"
        self.assertIn(f"Requires={dependency}", listener)
        self.assertIn(f"After={dependency}", listener)
        self.assertIn("CapabilityBoundingSet=", listener)
        firewall = (units / "coresome-public-ssh-firewall@.service").read_text()
        self.assertIn("Type=oneshot", firewall)
        self.assertIn("configure-public-ssh-firewall.sh enable %i", firewall)
        self.assertNotIn("[Install]", firewall)


class FakePublicSshGateway:
    def __init__(self) -> None:
        self.revocations: list[dict] = []
        self.scope_revocations: list[dict] = []

    def revoke_public_ssh_key(self, **payload: object) -> dict:
        self.revocations.append(dict(payload))
        return {"revoked": 1}

    def revoke_scope(self, **payload: object) -> dict:
        self.scope_revocations.append(dict(payload))
        return {"revoked_sessions": 1}


class PublicSshCommercialTests(unittest.TestCase):
    def setUp(self) -> None:
        self.f = CommercialFixture()
        self.gateway = FakePublicSshGateway()
        self.f.service.gateway = self.gateway
        self.f.config["public_ssh"] = {
            "enabled": True,
            "host": "31.97.46.227",
            "port": 2222,
            "host_key_fingerprint": "SHA256:" + "A" * 43,
        }

    def tearDown(self) -> None:
        self.f.close()

    def _deploy(self, auth: dict, *, ssh_key_id: str = "") -> dict:
        offer = self.f.service.public_offers({"min_gpus": "1"})["offers"][0]
        payload = {
            "name": "public-ssh-test",
            "offer_id": offer["id"],
            "template_id": "pytorch-cuda",
            "gpu_count": 1,
            "storage_gb": 20,
            "ssh_key_id": ssh_key_id,
            "env": {},
        }
        quote = self.f.service.pricing_quote(
            payload["offer_id"],
            payload["template_id"],
            gpu_count=1,
            storage_gb=20,
        )
        payload.update(
            {
                "expected_pricing_version": quote["pricing_version"],
                "expected_policy_version": quote["policy_version"],
                "expected_hourly_usd": quote["totals"]["per_hour_usd"],
            }
        )
        return self.f.service.deploy_instance(
            auth,
            payload,
            idempotency_key="public-" + str(uuid.uuid4()),
        )

    def _mark_ready(self, deployment_id: str) -> tuple[str, str]:
        connection = self.f.service._connection()
        try:
            row = connection.execute(
                """
                SELECT infra_instance_id, public_ssh_route
                FROM deployments WHERE id = ?
                """,
                (deployment_id,),
            ).fetchone()
            infra_instance_id = str(row["infra_instance_id"])
            route = str(row["public_ssh_route"])
            with self.f.service.database.transaction(connection):
                connection.execute(
                    "UPDATE deployments SET status = 'READY' WHERE id = ?",
                    (deployment_id,),
                )
        finally:
            connection.close()
        self.f.infra.instances[infra_instance_id]["status"] = "READY"
        return infra_instance_id, route

    def test_browser_only_deploy_gets_public_route_and_key_later(self) -> None:
        deployed = self._deploy(self.f.customer_auth)
        infra_instance_id, route = self._mark_ready(deployed["id"])
        self.assertRegex(route, r"^cs-[0-9a-f]{20}$")
        initial = self.f.service.instance_detail(
            self.f.customer_auth, deployed["id"]
        )
        self.assertIsNone(initial["ssh"])
        self.assertFalse(initial["public_ssh"]["available"])
        self.assertIn("SSH public key", initial["public_ssh"]["reason"])

        key_value, key_type, key_base64 = public_key(b"a" * 32)
        key = self.f.service.add_ssh_key(
            self.f.customer_auth,
            {"name": "laptop", "public_key": key_value},
        )
        updated = self.f.service.instance_detail(
            self.f.customer_auth, deployed["id"]
        )
        self.assertTrue(updated["public_ssh"]["available"])
        self.assertEqual(updated["ssh"]["mode"], "public")
        self.assertIn(route, updated["ssh"]["command"])
        self.assertIn("31.97.46.227", updated["ssh"]["command"])
        self.assertTrue(updated["ssh"]["publicly_exposed"])

        decision = self.f.service.authorize_public_ssh(
            {
                "route_username": route,
                "key_type": key_type,
                "key_base64": key_base64,
                "key_fingerprint": ssh_fingerprint(key_value),
                "check_only": False,
            },
            ip_hash=hashlib.sha256(b"198.51.100.10").hexdigest(),
        )
        self.assertTrue(decision["active"])
        self.assertEqual(decision["deployment_id"], deployed["id"])
        self.assertEqual(decision["infra_instance_id"], infra_instance_id)
        self.assertEqual(decision["key_id"], key["id"])

        check = self.f.service.authorize_public_ssh(
            {
                "route_username": route,
                "key_type": key_type,
                "key_base64": key_base64,
                "key_fingerprint": ssh_fingerprint(key_value),
                "check_only": True,
            }
        )
        self.assertTrue(check["active"])

    def test_authorization_audit_uses_mvcc_not_serialized_writer_lock(self) -> None:
        key_value, key_type, key_base64 = public_key(b"z" * 32)
        self.f.service.add_ssh_key(
            self.f.customer_auth,
            {"name": "laptop", "public_key": key_value},
        )
        deployed = self._deploy(self.f.customer_auth)
        _, route = self._mark_ready(deployed["id"])
        with mock.patch.object(
            self.f.service.database,
            "transaction",
            wraps=self.f.service.database.transaction,
        ) as transaction:
            decision = self.f.service.authorize_public_ssh(
                {
                    "route_username": route,
                    "key_type": key_type,
                    "key_base64": key_base64,
                    "key_fingerprint": ssh_fingerprint(key_value),
                    "check_only": False,
                }
            )
        self.assertTrue(decision["active"])
        transaction.assert_called_once_with(mock.ANY, immediate=False)

    def test_public_deploy_does_not_install_personal_key(self) -> None:
        key_value, _, _ = public_key(b"b" * 32)
        key = self.f.service.add_ssh_key(
            self.f.customer_auth,
            {"name": "laptop", "public_key": key_value},
        )
        deployed = self._deploy(
            self.f.customer_auth, ssh_key_id=key["id"]
        )
        create_calls = [
            call for call in self.f.infra.calls if call[0] == "create"
        ]
        self.assertEqual(len(create_calls), 1)
        installed = create_calls[0][1]["ssh_public_key"]
        self.assertNotEqual(installed, key_value)
        self.assertIn("browser-only", installed)
        self.assertTrue(deployed["public_ssh"]["route"])

    def test_other_account_and_wrong_route_are_denied(self) -> None:
        key_a, key_type, blob_a = public_key(b"c" * 32)
        self.f.service.add_ssh_key(
            self.f.customer_auth, {"name": "a", "public_key": key_a}
        )
        key_b, _, blob_b = public_key(b"d" * 32)
        self.f.service.add_ssh_key(
            self.f.other_auth, {"name": "b", "public_key": key_b}
        )
        deployed = self._deploy(self.f.customer_auth)
        _, route = self._mark_ready(deployed["id"])

        own = self.f.service.authorize_public_ssh(
            {
                "route_username": route,
                "key_type": key_type,
                "key_base64": blob_a,
                "key_fingerprint": ssh_fingerprint(key_a),
                "check_only": True,
            }
        )
        self.assertTrue(own["active"])
        other = self.f.service.authorize_public_ssh(
            {
                "route_username": route,
                "key_type": key_type,
                "key_base64": blob_b,
                "key_fingerprint": ssh_fingerprint(key_b),
                "check_only": True,
            }
        )
        self.assertFalse(other["active"])
        wrong_route = self.f.service.authorize_public_ssh(
            {
                "route_username": "cs-" + "0" * 20,
                "key_type": key_type,
                "key_base64": blob_a,
                "key_fingerprint": ssh_fingerprint(key_a),
                "check_only": True,
            }
        )
        self.assertFalse(wrong_route["active"])

    def test_key_revocation_closes_authorization_and_can_be_restored(self) -> None:
        key_value, key_type, key_base64 = public_key(b"e" * 32)
        key = self.f.service.add_ssh_key(
            self.f.customer_auth,
            {"name": "laptop", "public_key": key_value},
        )
        deployed = self._deploy(self.f.customer_auth)
        _, route = self._mark_ready(deployed["id"])
        payload = {
            "route_username": route,
            "key_type": key_type,
            "key_base64": key_base64,
            "key_fingerprint": ssh_fingerprint(key_value),
            "check_only": True,
        }
        self.assertTrue(self.f.service.authorize_public_ssh(payload)["active"])

        connection = self.f.service._connection()
        try:
            with self.f.service.database.transaction(connection):
                connection.execute(
                    "UPDATE deployments SET ssh_key_id = ? WHERE id = ?",
                    (key["id"], deployed["id"]),
                )
        finally:
            connection.close()
        result = self.f.service.delete_ssh_key(
            self.f.customer_auth, key["id"]
        )
        self.assertEqual(result, {"deleted": True, "revoked": True})
        self.assertEqual(self.gateway.revocations[-1]["key_fingerprint"], ssh_fingerprint(key_value))
        self.assertFalse(self.f.service.authorize_public_ssh(payload)["active"])
        self.assertEqual(self.f.service.list_ssh_keys(self.f.customer_auth), [])

        restored = self.f.service.add_ssh_key(
            self.f.customer_auth,
            {"name": "laptop restored", "public_key": key_value},
        )
        self.assertEqual(restored["id"], key["id"])
        self.assertTrue(self.f.service.authorize_public_ssh(payload)["active"])

    def test_stop_and_suspension_invalidate_public_ssh(self) -> None:
        key_value, key_type, key_base64 = public_key(b"f" * 32)
        self.f.service.add_ssh_key(
            self.f.customer_auth,
            {"name": "laptop", "public_key": key_value},
        )
        deployed = self._deploy(self.f.customer_auth)
        _, route = self._mark_ready(deployed["id"])
        payload = {
            "route_username": route,
            "key_type": key_type,
            "key_base64": key_base64,
            "key_fingerprint": ssh_fingerprint(key_value),
            "check_only": True,
        }
        self.f.service.stop_instance(
            self.f.customer_auth, deployed["id"]
        )
        self.assertFalse(self.f.service.authorize_public_ssh(payload)["active"])

        self.f.service.start_instance(
            self.f.customer_auth, deployed["id"]
        )
        self._mark_ready(deployed["id"])
        self.assertTrue(self.f.service.authorize_public_ssh(payload)["active"])
        self.f.service.admin_update_account(
            self.f.admin_auth,
            self.f.customer["id"],
            {"status": "SUSPENDED", "reason": "security test"},
        )
        self.assertFalse(self.f.service.authorize_public_ssh(payload)["active"])


class PublicSshGatewayStoreTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.store = GatewayStore(
            str(Path(self.temporary.name) / "gateway.db"),
            str(ROOT / "gateway" / "migrations"),
        )
        self.grant = {
            "route_username": "cs-" + "a" * 20,
            "key_type": "ssh-ed25519",
            "key_base64": "AAAA",
            "key_fingerprint": "SHA256:" + "A" * 43,
            "user_id": "usr-a",
            "deployment_id": "dep-a",
            "infra_instance_id": "inst-a",
            "key_id": "key-a",
        }

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def test_one_time_grant_lease_and_scope_revocation(self) -> None:
        token, grant = self.store.create_public_ssh_grant(
            self.grant, ttl_s=30, ip_hash="a" * 64
        )
        consumed = self.store.consume_public_ssh_grant(token)
        self.assertIsNotNone(consumed)
        self.assertIsNone(self.store.consume_public_ssh_grant(token))
        lease = self.store.create_public_ssh_lease(
            consumed,
            access_id="access-a",
            expires_at=time.time() + 3600,
        )
        active = self.store.public_ssh_lease(lease["id"])
        self.assertEqual(active["deployment_id"], "dep-a")
        access_ids, count = self.store.revoke_public_ssh_scope(
            reason="stop", deployment_id="dep-a"
        )
        self.assertEqual(access_ids, ["access-a"])
        self.assertGreaterEqual(count, 1)
        revoked = self.store.public_ssh_lease(lease["id"])
        self.assertIsNotNone(revoked["revoked_at"])

    def test_rate_limit_is_bounded_by_ip_and_route(self) -> None:
        outcomes = [
            self.store.public_ssh_rate_allowed(
                ip_hash="b" * 64,
                route_username="cs-" + "b" * 20,
                ip_limit=2,
                route_limit=5,
                window_s=60,
            )
            for _ in range(4)
        ]
        self.assertEqual(outcomes, [True, True, False, False])

    def test_idle_lease_cleanup_returns_backend_access_id(self) -> None:
        token, _ = self.store.create_public_ssh_grant(
            self.grant, ttl_s=30, ip_hash="c" * 64
        )
        consumed = self.store.consume_public_ssh_grant(token)
        lease = self.store.create_public_ssh_lease(
            consumed,
            access_id="access-idle",
            expires_at=time.time() + 3600,
        )
        connection = self.store.database.connect()
        try:
            connection.execute(
                "UPDATE public_ssh_leases SET last_seen_at = ? WHERE id = ?",
                (time.time() - 120, lease["id"]),
            )
        finally:
            connection.close()
        cleaned = self.store.cleanup_public_ssh(30)
        self.assertEqual(cleaned["leases"], ["access-idle"])


if __name__ == "__main__":
    unittest.main()
