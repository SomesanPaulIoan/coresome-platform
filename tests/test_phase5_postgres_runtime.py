from __future__ import annotations

import concurrent.futures
import copy
import hmac
import hashlib
import json
import math
import os
import secrets
import shutil
import sqlite3
import statistics
import tempfile
import threading
import time
import unittest
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

try:
    import psycopg
except ImportError:  # pragma: no cover
    psycopg = None

from commercial.billing import BillingPlatform
from commercial.bnr import BNRService
from commercial.config import DEFAULTS
from commercial.financial_ledger import FinancialLedger, LedgerError
from commercial.founder_notifications import FounderNotificationService
from commercial.email_delivery import TransactionalEmailService
from commercial.fiscal_thresholds import FiscalThresholdMonitor
from commercial.invoicing import InvoiceProcessor
from commercial.security import token_hash
from commercial.service import CommercialService
from coresome.core import CoreError, Orchestrator
from coresome.database import Database
from coresome.included_resources import GIB
from coresome.scheduler import NoCapacityError
from gateway.store import GatewayStore
from scripts.phase15.reset_invited_account import reset_invited_account
from tests.test_commercial_platform import FakeInfra
from tests.test_phase1_core import CoreFixture, SSH_KEY as CORE_SSH_KEY
from tests.test_phase5_billing import BNR_XML, FakeInvoiceClient, FakeRevolut


ROOT = Path(__file__).resolve().parents[1]
ADMIN_URL = os.environ.get(
    "CORESOME_TEST_POSTGRES_ADMIN_URL",
    "postgresql://postgres@127.0.0.1:55432/postgres",
)
POSTGRES_AVAILABLE = bool(psycopg is not None and os.environ.get("CORESOME_TEST_POSTGRES", "1") == "1")


def _database_url(base: str, name: str) -> str:
    parsed = urlsplit(base)
    return urlunsplit((parsed.scheme, parsed.netloc, "/" + name, parsed.query, parsed.fragment))


@unittest.skipUnless(POSTGRES_AVAILABLE, "isolated PostgreSQL test server is not configured")
class Phase5PostgresRuntimeTests(unittest.TestCase):
    def setUp(self) -> None:
        self.prefix = "c5_" + secrets.token_hex(5)
        self.databases = {}
        self.roles: list[str] = []
        admin = psycopg.connect(ADMIN_URL, autocommit=True)
        try:
            for service in ("control", "commercial", "gateway"):
                name = f"{self.prefix}_{service}"
                admin.execute(f'CREATE DATABASE "{name}" TEMPLATE template0 ENCODING \'UTF8\'')
                self.databases[service] = _database_url(ADMIN_URL, name)
        finally:
            admin.close()
        self._objects: list[Database] = []

    def tearDown(self) -> None:
        for database in self._objects:
            database.close()
        admin = psycopg.connect(ADMIN_URL, autocommit=True)
        try:
            for url in self.databases.values():
                name = urlsplit(url).path.lstrip("/")
                admin.execute(
                    "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
                    "WHERE datname = %s AND pid <> pg_backend_pid()",
                    (name,),
                )
                admin.execute(f'DROP DATABASE IF EXISTS "{name}"')
            for role in self.roles:
                admin.execute(f'DROP ROLE IF EXISTS "{role}"')
        finally:
            admin.close()

    def _db(self, service: str) -> Database:
        migrations = {
            "control": ROOT / "migrations",
            "commercial": ROOT / "commercial" / "migrations",
            "gateway": ROOT / "gateway" / "migrations",
        }[service]
        database = Database(self.databases[service], migrations)
        self._objects.append(database)
        return database

    def test_thermal_review_permission_cannot_release_or_outlive_local_claim(self) -> None:
        db = self._db("control")
        db.migrate()
        fixture = CoreFixture()
        self.addCleanup(fixture.close)
        core = fixture.core = Orchestrator(db, fixture.config)
        host = "thermal-test"
        uid, peer = fixture.add_host(host, "cef00001", 2)
        core.config["thermal_review_uuids_by_host"] = {host: [uid]}
        incident = "a" * 32

        def heartbeat(claims):
            payload = {
                "cpu_threads": 48, "memory_total_mb": 128000, "disk_free_gb": 1800,
                "gpus": [
                    {"uuid": uid, "model": "Test GPU", "health": {"status": "ok"},
                     "mining_enabled": True, "mining_active": False,
                     "thermal": {"review_id": incident, "sample_at": time.time(),
                                 "blocked": True, "isolate": True, "status": "inspection"}},
                    {"uuid": peer, "model": "Test GPU", "health": {"status": "ok"},
                     "mining_enabled": True, "mining_active": True},
                ],
            }
            if claims is not None:
                payload["local_claims"] = claims
            return core.heartbeat(host, payload).get("thermal_review_ids", {})

        self.assertEqual(heartbeat(None), {})
        self.assertEqual(heartbeat([]), {uid: incident})
        boards = {g["uuid"]: g for g in core.overview()["gpus"]}
        self.assertFalse(boards[uid]["commercial_qualified"])
        self.assertTrue(boards[peer]["commercial_qualified"])
        self.assertEqual(heartbeat([{"allocation_id": "unreconciled", "gpu_uuids": [uid]}]), {})
        boards = {g["uuid"]: g for g in core.overview()["gpus"]}
        self.assertTrue(boards[uid]["orphaned_local_claim"])
        self.assertFalse(boards[uid]["commercial_qualified"])
        self.assertTrue(boards[peer]["commercial_qualified"])

    def test_cache_storage_and_workspace_admission_share_one_postgres_transaction(self) -> None:
        database = self._db("control")
        database.migrate()
        manifests = tempfile.TemporaryDirectory()
        self.addCleanup(manifests.cleanup)
        for cache_id in ("fixture-model", "other-model"):
            manifest = {
                "schema_version": 1, "cache_id": cache_id, "model_id": "Fixture/Model",
                "visibility": "public", "requires_token": False, "revision": "d" * 40,
                "license": {"spdx": "Apache-2.0", "redistribution_allowed": True, "reviewed_by": "test"},
                "total_bytes": 24 * GIB, "files": [
                    {"path": "weights.safetensors", "size_bytes": 24 * GIB, "sha256": "e" * 64},
                ],
            }
            Path(manifests.name, cache_id + ".json").write_text(json.dumps(manifest))
        config = {
            "heartbeat_timeout_s": 60, "command_timeout_s": 45,
            "included_resources_effective_at": "2026-01-01T00:00:00+00:00",
            "storage_infrastructure_reserve_gb": 0,
            "model_cache_manifest_dir": manifests.name,
        }
        core = Orchestrator(database, config)
        fixture = CoreFixture()
        self.addCleanup(fixture.close)
        fixture.core = core
        host = "cache-rig"
        uuids = fixture.add_host(host, "cafefeed", 1)

        def sample(available: int, finished=()):
            core.heartbeat(host, {
                "hostname": host, "agent_version": "test", "cpu_threads": 48,
                "memory_total_mb": 128000, "disk_total_gb": 100, "disk_free_gb": available,
                "storage": {"workspace_filesystem": {
                    "total_bytes": 100 * GIB, "available_bytes": available * GIB,
                    "filesystem_device": 19, "materialized_by_instance": {},
                }},
                "model_cache": {"filesystem_device": 19, "reservation_protocol": 1,
                                "entries": [], "used_bytes": 0, "budget_bytes": 100 * GIB},
                "finished_cache_reservations": list(finished),
                "gpus": [{"uuid": uuid, "model": "Test GPU", "vram_mb": 16000,
                          "driver_version": "580.0", "health": {"status": "ok"},
                          "mining_enabled": True, "mining_active": True} for uuid in uuids],
            })

        def budget():
            with core.connection() as connection:
                return core.scheduler.included_storage_budget(
                    connection, connection.execute("SELECT * FROM hosts WHERE host_id = ?", (host,)).fetchone(),
                )

        def reserve(cache_id="fixture-model"):
            return core.request_model_cache_action(host, "sync", {"cache_ids": [cache_id]})

        sample(60)
        self.assertEqual(budget()["included_allocatable_bytes"], 40 * GIB)
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            first, same = list(pool.map(reserve, ("fixture-model", "fixture-model")))
        self.assertEqual(first["command_id"], same["command_id"])
        self.assertLess(budget()["included_allocatable_bytes"], 16 * GIB)
        with self.assertRaisesRegex(CoreError, "another.*reservation"):
            reserve("other-model")
        with self.assertRaisesRegex(CoreError, "referenced or being imported"):
            core.request_model_cache_action(host, "cleanup", {"cache_ids": ["fixture-model"]})
        request = {
            "owner": "physical-fixture", "name": "workspace-race", "gpu_count": 1, "vcpus": 4,
            "memory_mb": 8192, "storage_gb": 32, "ssh_public_key": CORE_SSH_KEY,
            "image": "fixture/ubuntu:test", "preferred_host": host,
            "included_resources_effective_at": config["included_resources_effective_at"],
        }
        with self.assertRaises(NoCapacityError):
            core.scheduler.create_instance(request, "cache-workspace-pressure")

        claim = core.claim_command(host)
        self.assertEqual(claim["id"], first["command_id"])
        with core.connection() as connection:
            connection.execute("UPDATE commands SET claimed_at = ? WHERE id = ?", (time.time()-50, claim["id"]))
            connection.execute(
                "UPDATE model_cache_storage_reservations SET created_at = ?, expires_at = ? WHERE command_id = ?",
                (time.time()-100, time.time()-50, claim["id"]),
            )
        retry = core.claim_command(host)
        self.assertEqual(retry["id"], claim["id"])
        self.assertEqual(retry["attempt"], 2)
        core.command_result(host, claim["id"], success=True, result={"state": "ready"}, error=None)
        self.assertGreater(budget()["cache_outstanding_bytes"], 24 * GIB)
        sample(36)
        self.assertGreater(budget()["cache_outstanding_bytes"], 24 * GIB)
        sample(36, [claim["id"]])
        self.assertEqual(budget()["cache_outstanding_bytes"], 0)
        self.assertEqual(budget()["included_allocatable_bytes"], 16 * GIB)

        sample(60)
        second = reserve("other-model")
        with core.connection() as connection:
            connection.execute(
                "UPDATE model_cache_storage_reservations SET created_at = ?, expires_at = ? WHERE command_id = ?",
                (time.time()-100, time.time()-50, second["command_id"]),
            )
        self.assertIsNone(core.claim_command(host))
        self.assertEqual(budget()["cache_outstanding_bytes"], 0)

        start = threading.Barrier(2)
        def race_cache():
            start.wait(timeout=5)
            try:
                reserve()
                return "cache"
            except CoreError:
                return None

        def race_workspace():
            start.wait(timeout=5)
            try:
                core.scheduler.create_instance(request | {"storage_gb": 40}, "workspace-cache-race")
                return "workspace"
            except NoCapacityError:
                return None

        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            competing = [pool.submit(race_cache), pool.submit(race_workspace)]
        outcomes = [job.result() for job in competing]
        self.assertEqual(sum(result is not None for result in outcomes), 1, outcomes)
        combined = budget()
        self.assertLessEqual(
            combined["workspace_outstanding_bytes"] + combined["cache_outstanding_bytes"], 40 * GIB,
        )

    def test_fresh_postgres_baselines_queries_and_append_only_financial_ledger(self) -> None:
        for service in ("control", "commercial", "gateway"):
            database = self._db(service)
            applied = database.migrate()
            expected = ["postgres:001_baseline"]
            if service == "control":
                expected.append("postgres:002_phase5_2_commercial_observations")
                expected.append("postgres:003_founder_notification_relay")
                expected.append("postgres:004_workspace_filesystem_sample")
                expected.append("postgres:005_model_cache_storage_reservations")
            if service == "commercial":
                expected.append("postgres:002_theme_preference_two_state")
                expected.append("postgres:003_phase5_1_email_integration")
                expected.append("postgres:004_billing_notification_cancelled_status")
                expected.append("postgres:005_phase5_2_payment_hardening")
                expected.append("postgres:006_phase5_2_financial_monitoring")
                expected.append("postgres:007_phase5_customer_image_security")
                expected.append("postgres:008_phase6_invitations_promotions")
                expected.append("postgres:009_phase7_remove_simulated_funding")
                expected.append("postgres:010_phase7_remediate_legacy_rebill")
                expected.append("postgres:011_phase7_remove_recreated_legacy_usage")
                expected.append("postgres:012_owner_test_ro_individual_non_vat")
                expected.append("postgres:013_phase7_1_billing_notifications")
                expected.append("postgres:014_phase7_2_billing_profiles")
                expected.append("postgres:015_phase7_3_checkout_readiness")
                expected.append("postgres:016_phase7_3_provider_currency_readiness")
                expected.append("postgres:017_phase9_commercial_activation")
                expected.append("postgres:018_phase10_global_checkout")
                expected.append("postgres:019_eu_us_individual_checkout")
                expected.append("postgres:020_global_checkout_exceptions")
                expected.append("postgres:021_unrestricted_global_checkout")
                expected.append("postgres:022_phase14_commercial_supply_chain")
                expected.append("postgres:023_phase14_promotion_campaign_limits")
                expected.append("postgres:024_legal_operations")
                expected.append("postgres:025_legal_contract_notices")
                expected.append("postgres:026_founding_beta_invitations")
                expected.append("postgres:027_founder_notifications")
                expected.append("postgres:028_invitation_reissue")
                expected.append("postgres:028_phase15_deployment_experience")
                expected.append("postgres:029_model_runtime_qualification")
                expected.append("postgres:030_inference_access")
                expected.append("postgres:031_discovery")
            self.assertEqual(applied, expected)
            self.assertEqual(database.migrate(), [])

        control = self._db("control")
        overview = Orchestrator(
            control,
            {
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
                "quarantined_gpu_uuids": {},
            },
        ).overview()
        self.assertEqual(overview["summary"]["hosts_total"], 0)

        database = self._db("commercial")
        connection = database.connect()
        try:
            with database.transaction(connection):
                connection.execute(
                    "INSERT OR IGNORE INTO users(id,email,display_name,password_hash,role,status,email_verified,theme_preference,created_at,updated_at) "
                    "VALUES (?,?,?,?, 'customer','APPROVED',1,'dark',?,?)",
                    ("usr-pg", "Pg@Example.Test", "PG User", "hash", 1, 1),
                )
                connection.execute(
                    "INSERT OR IGNORE INTO users(id,email,display_name,password_hash,role,status,email_verified,theme_preference,created_at,updated_at) "
                    "VALUES (?,?,?,?, 'customer','APPROVED',1,'dark',?,?)",
                    ("usr-pg-dup", "pg@example.test", "Duplicate", "hash", 1, 1),
                )
            row = connection.execute(
                "SELECT id, email, theme_preference FROM users WHERE id = ?",
                ("usr-pg",),
            ).fetchone()
            self.assertEqual(row[0], "usr-pg")
            self.assertEqual(row["email"], "Pg@Example.Test")
            self.assertEqual(row["theme_preference"], "dark")
            self.assertEqual(connection.execute("SELECT count(*) AS c FROM users").fetchone()["c"], 1)
            self.assertEqual(connection.execute("PRAGMA quick_check").fetchone()[0], "ok")
        finally:
            connection.close()

        ledger = FinancialLedger(database)
        connection = database.connect()
        try:
            with database.transaction(connection):
                entry, created = ledger.append(
                    connection,
                    user_id="usr-pg",
                    entry_type="CREDIT_PURCHASE",
                    amount_units=10_000_000_000,
                    idempotency_key="pg-purchase-1",
                    description="PostgreSQL ledger test",
                    created_by="test",
                )
            self.assertTrue(created)
            self.assertEqual(ledger.balance_usd(connection, "usr-pg"), "100.00000000")
            with self.assertRaises(Exception):
                connection.execute(
                    "UPDATE real_credit_ledger SET amount_units = 1 WHERE id = ?",
                    (entry.id,),
                )
            with self.assertRaises(Exception):
                connection.execute("DELETE FROM real_credit_ledger WHERE id = ?", (entry.id,))
        finally:
            connection.close()

        outcomes: list[str] = []

        def charge(index: int) -> None:
            charge_connection = database.connect()
            try:
                with database.transaction(charge_connection):
                    ledger.append(
                        charge_connection,
                        user_id="usr-pg",
                        entry_type="GPU_USAGE",
                        amount_units=-7_000_000_000,
                        idempotency_key=f"pg-charge-{index}",
                        description="Concurrent PostgreSQL charge",
                    )
                outcomes.append("ok")
            except LedgerError:
                outcomes.append("insufficient")
            finally:
                charge_connection.close()

        threads = [__import__("threading").Thread(target=charge, args=(index,)) for index in range(2)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertEqual(sorted(outcomes), ["insufficient", "ok"])

    def test_phase51_email_schema_and_identity_columns_on_postgresql(self) -> None:
        database = self._db("commercial")
        applied = database.migrate()
        self.assertIn("postgres:003_phase5_1_email_integration", applied)
        self.assertIn("postgres:004_billing_notification_cancelled_status", applied)
        connection = database.connect()
        try:
            tables = {
                row["table_name"]
                for row in connection.execute(
                    "SELECT table_name FROM information_schema.tables WHERE table_schema = 'public'"
                ).fetchall()
            }
            self.assertTrue(
                {
                    "email_identity_health",
                    "email_delivery_events",
                    "email_mailbox_state",
                    "email_threads",
                    "email_messages",
                    "email_attachments",
                    "contact_enquiries",
                    "contact_messages",
                    "promotion_campaigns",
                    "invitation_batches",
                    "promotional_credit_grants",
                    "promotional_credit_ledger",
                }.issubset(tables)
            )
            self.assertNotIn("credit_accounts", tables)
            self.assertNotIn("billing_entries", tables)
            archive_tables = {
                row["table_name"]
                for row in connection.execute(
                    "SELECT table_name FROM information_schema.tables "
                    "WHERE table_schema = 'coresome_audit_archive'"
                ).fetchall()
            }
            self.assertTrue(
                {
                    "simulated_credit_accounts",
                    "simulated_billing_entries",
                    "simulated_usage_snapshots",
                    "simulated_audit_events",
                    "simulated_deployment_events",
                    "simulated_funding_removal_manifest",
                    "simulated_usage_meters",
                    "phase7_cleanup_remediation_manifest",
                    "phase7_legacy_usage_final_cleanup_manifest",
                }.issubset(archive_tables)
            )
            with database.transaction(connection):
                connection.execute(
                    "INSERT INTO users(id,email,display_name,password_hash,role,status,email_verified,created_at,updated_at) "
                    "VALUES ('usr-pg-email','pg-email@example.test','Email','hash','customer','APPROVED',1,1,1)"
                )
                connection.execute(
                    """
                    INSERT INTO transactional_email_outbox(
                        id,recipient_email,template,subject,variables_json,
                        deduplication_key,status,created_at,updated_at
                    ) VALUES ('mail-pg','pg-email@example.test','deployment_confirmed',
                              'Deployment','{}','dedupe-pg','QUEUED',1,1)
                    """
                )
                connection.execute(
                    """
                    INSERT INTO billing_notification_events(
                        id,user_id,identity,kind,deduplication_key,payload_json,
                        status,created_at
                    ) VALUES ('billing-pg','usr-pg-email','billing','REFUND_CONFIRMED',
                              'refund-pg','{}','PENDING_EMAIL_CREDENTIALS',1)
                    """
                )
                connection.execute(
                    "UPDATE billing_notification_events SET status='CANCELLED' "
                    "WHERE id='billing-pg'"
                )
            outbox = connection.execute(
                "SELECT identity FROM transactional_email_outbox WHERE id = 'mail-pg'"
            ).fetchone()
            self.assertEqual(outbox["identity"], "noreply")
            self.assertEqual(
                connection.execute(
                    "SELECT status FROM billing_notification_events WHERE id='billing-pg'"
                ).fetchone()["status"],
                "CANCELLED",
            )
            self.assertEqual(
                connection.execute(
                    "SELECT count(*) FROM email_identity_health"
                ).fetchone()[0],
                5,
            )
        finally:
            connection.close()

    def test_access_revocation_command_results_use_postgresql_boolean_parameters(self) -> None:
        database = self._db("control")
        database.migrate()
        now = 1_800_000_000.0
        connection = database.connect()
        try:
            with database.transaction(connection):
                connection.execute(
                    "INSERT INTO hosts(host_id,name,location,status,created_at,updated_at) "
                    "VALUES (?,?,?,?,?,?)",
                    ("rig-pg", "Rig PG", "Test", "ONLINE", now, now),
                )
                connection.execute(
                    "INSERT INTO allocations(id,instance_id,host_id,requested_gpu_count,"
                    "vcpus,memory_mb,disk_gb,image,status,fence_token,idempotency_key,created_at) "
                    "VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                    (
                        "alloc-pg",
                        "inst-pg",
                        "rig-pg",
                        1,
                        8,
                        8192,
                        20,
                        "example/image",
                        "ACTIVE",
                        "fence-pg",
                        "idem-pg",
                        now,
                    ),
                )
                connection.execute(
                    "INSERT INTO instances(id,allocation_id,owner,name,host_id,image,"
                    "gpu_count,vcpus,memory_mb,disk_gb,ssh_public_key,status,created_at,updated_at) "
                    "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (
                        "inst-pg",
                        "alloc-pg",
                        "owner-pg",
                        "instance-pg",
                        "rig-pg",
                        "example/image",
                        1,
                        8,
                        8192,
                        20,
                        "ssh-ed25519 AAAA",
                        "READY",
                        now,
                        now,
                    ),
                )
                for suffix in ("success", "failure"):
                    connection.execute(
                        "INSERT INTO workspace_access_sessions(id,instance_id,host_id,tool,"
                        "public_key,key_fingerprint,state,command_id,created_at,expires_at) "
                        "VALUES (?,?,?,?,?,?,?,?,?,?)",
                        (
                            f"access-{suffix}",
                            "inst-pg",
                            "rig-pg",
                            "ssh",
                            "ssh-ed25519 AAAA",
                            "SHA256:test",
                            "ACTIVE",
                            f"cmd-{suffix}",
                            now,
                            now + 300,
                        ),
                    )
                    connection.execute(
                        "INSERT INTO commands(id,host_id,kind,instance_id,idempotency_key,"
                        "payload_json,state,available_at,claimed_at,created_at) "
                        "VALUES (?,?,?,?,?,?,?,?,?,?)",
                        (
                            f"cmd-{suffix}",
                            "rig-pg",
                            "revoke_access_key",
                            "inst-pg",
                            f"idem-{suffix}",
                            json.dumps({"access_id": f"access-{suffix}"}),
                            "inflight",
                            now,
                            now,
                            now,
                        ),
                    )

            orchestrator = Orchestrator(
                database,
                {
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
                    "quarantined_gpu_uuids": {},
                },
            )
            self.assertEqual(
                orchestrator.command_result(
                    "rig-pg",
                    "cmd-success",
                    success=True,
                    result={},
                    error=None,
                )["state"],
                "completed",
            )
            self.assertEqual(
                orchestrator.command_result(
                    "rig-pg",
                    "cmd-failure",
                    success=False,
                    result={},
                    error="revocation failed",
                )["state"],
                "failed",
            )
            success_row = connection.execute(
                "SELECT state,error FROM workspace_access_sessions WHERE id = ?",
                ("access-success",),
            ).fetchone()
            failure_row = connection.execute(
                "SELECT state,error FROM workspace_access_sessions WHERE id = ?",
                ("access-failure",),
            ).fetchone()
            self.assertEqual(success_row["state"], "REVOKED")
            self.assertIsNone(success_row["error"])
            self.assertEqual(failure_row["state"], "REVOKED")
            self.assertEqual(failure_row["error"], "revocation failed")
        finally:
            connection.close()

    def test_least_privilege_application_role_uses_imported_schema(self) -> None:
        for service in ("control", "commercial", "gateway"):
            self._db(service).migrate()
        role = f"{self.prefix}_app"
        password = secrets.token_hex(16)
        database = urlsplit(self.databases["control"]).path.lstrip("/")
        admin = psycopg.connect(ADMIN_URL, autocommit=True)
        target_admin = psycopg.connect(self.databases["control"], autocommit=True)
        try:
            admin.execute(
                f'CREATE ROLE "{role}" LOGIN NOSUPERUSER NOCREATEDB '
                f"NOCREATEROLE NOINHERIT NOREPLICATION NOBYPASSRLS "
                f"PASSWORD '{password}'"
            )
            self.roles.append(role)
            admin.execute(f'REVOKE ALL ON DATABASE "{database}" FROM PUBLIC')
            admin.execute(
                f'GRANT CONNECT, TEMPORARY ON DATABASE "{database}" TO "{role}"'
            )
            target_admin.execute('REVOKE ALL ON SCHEMA public FROM PUBLIC')
            target_admin.execute(f'GRANT USAGE ON SCHEMA public TO "{role}"')
            target_admin.execute(
                f'GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO "{role}"'
            )
            target_admin.execute(
                f'GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO "{role}"'
            )
        finally:
            target_admin.close()
            admin.close()
        parsed = urlsplit(self.databases["control"])
        host = parsed.hostname or "127.0.0.1"
        port = parsed.port or 5432
        app_url = f"postgresql://{role}:{password}@{host}:{port}/{database}"
        database_app = Database(app_url, ROOT / "migrations")
        self._objects.append(database_app)
        self.assertEqual(database_app.migrate(), [])
        connection = database_app.connect()
        try:
            self.assertFalse(
                connection.execute(
                    "SELECT has_schema_privilege(current_user, 'public', 'CREATE') AS allowed"
                ).fetchone()["allowed"]
            )
            self.assertIsNotNone(
                connection.execute(
                    "SELECT version FROM schema_migrations WHERE version = 'postgres:001_baseline'"
                ).fetchone()
            )
        finally:
            connection.close()

    def test_phase9_fiscal_thresholds_and_efactura_schema_on_postgresql(self) -> None:
        database = self._db("commercial")
        applied = database.migrate()
        self.assertIn("postgres:017_phase9_commercial_activation", applied)
        now = datetime(2026, 12, 24, 10, 0, tzinfo=timezone.utc).timestamp()
        monitor = FiscalThresholdMonitor(
            database,
            {
                "public_origin": "https://coresome.eu",
                "email_delivery": {
                    "enabled": False,
                    "test_recipient": "owner@example.test",
                    "fiscal_alert_recipient": "owner@example.test",
                },
            },
            clock=lambda: now,
        )
        before = monitor.overview(now=now)
        self.assertEqual(
            {item["id"] for item in before["policies"]},
            {"eu-tbe-b2c-10000-eur", "ro-small-business-platform-turnover"},
        )
        updated = monitor.update_policy(
            "ro-small-business-platform-turnover",
            {
                "threshold_amount": "3000.00",
                "threshold_currency": "RON",
                "warning_percentages": [70, 85, 95, 100],
                "enabled": True,
                "evidence_ref": "tests/test_phase5_postgres_runtime.py",
                "confirm": True,
            },
            actor="usr-pg-test",
            now=now,
        )
        ro = next(
            item
            for item in updated["policies"]
            if item["id"] == "ro-small-business-platform-turnover"
        )
        self.assertTrue(ro["enabled"])
        self.assertEqual(ro["threshold_amount_minor"], 300000)
        self.assertEqual(ro["threshold_currency"], "RON")
        connection = database.connect()
        try:
            columns = {
                row["column_name"]
                for row in connection.execute(
                    "SELECT column_name FROM information_schema.columns "
                    "WHERE table_name = 'invoice_records'"
                ).fetchall()
            }
            self.assertTrue(
                {
                    "efactura_status",
                    "efactura_note",
                    "efactura_evidence_ref",
                    "efactura_updated_by",
                    "efactura_updated_at",
                }.issubset(columns)
            )
        finally:
            connection.close()

    def test_theme_migration_normalizes_legacy_system_preference(self) -> None:
        with tempfile.TemporaryDirectory(prefix="coresome-theme-migration-") as temporary:
            migrations = Path(temporary)
            postgres = migrations / "postgres"
            postgres.mkdir()
            source = ROOT / "commercial" / "migrations" / "postgres"
            shutil.copy(source / "001_baseline.sql", postgres / "001_baseline.sql")
            database = Database(self.databases["commercial"], migrations)
            self._objects.append(database)
            self.assertEqual(database.migrate(), ["postgres:001_baseline"])
            connection = database.connect()
            try:
                with database.transaction(connection):
                    connection.execute(
                        "INSERT INTO users(id,email,display_name,password_hash,role,status,email_verified,theme_preference,created_at,updated_at) "
                        "VALUES (?,?,?,?,'customer','APPROVED',1,'system',?,?)",
                        ("usr-legacy-theme", "theme@example.test", "Theme", "hash", 1, 1),
                    )
                shutil.copy(
                    source / "002_theme_preference_two_state.sql",
                    postgres / "002_theme_preference_two_state.sql",
                )
                self.assertEqual(
                    database.migrate(),
                    ["postgres:002_theme_preference_two_state"],
                )
                row = connection.execute(
                    "SELECT theme_preference FROM users WHERE id = ?",
                    ("usr-legacy-theme",),
                ).fetchone()
                self.assertEqual(row["theme_preference"], "dark")
            finally:
                connection.close()

    def test_70_gpu_postgresql_scheduler_concurrency(self) -> None:
        database = self._db("control")
        database.migrate()
        config = {
            "heartbeat_timeout_s": 60,
            "command_timeout_s": 120,
            "host_vcpu_reserve": 4,
            "host_memory_reserve_mb": 8192,
            "host_disk_reserve_gb": 50,
            "storage_infrastructure_reserve_gb": 50,
            "resource_fairness": {"gpu_proportional": True, "max_share_fraction": 1.0},
            "quarantined_gpu_uuids": {},
        }
        core = Orchestrator(database, config)
        host_counts = [("pg-rig1", 20), ("pg-rig2", 20), ("pg-rig3", 20), ("pg-rig4", 10)]
        for host_id, count in host_counts:
            token, _ = core.create_enrollment_token(host_id, host_id, "test")
            core.complete_enrollment(
                host_id=host_id,
                token=token,
                cert_fingerprint=hashlib.sha256(host_id.encode()).hexdigest(),
                cert_pem="unused",
            )
            gpus = []
            for index in range(count):
                gpu_uuid = f"GPU-{host_id}-{index:04d}-0000-000000000000"
                gpus.append(
                    {
                        "uuid": gpu_uuid,
                        "alias": f"{index:02x}",
                        "pci_bus_id": f"0000:{index + 1:02x}:00.0",
                        "model": "Synthetic 70-GPU Test",
                        "vram_mb": 16000,
                        "driver_version": "580.0",
                        "temperature_c": 55,
                        "power_draw_w": 200,
                        "power_limit_w": 320,
                        "pcie_gen_current": 4,
                        "pcie_gen_max": 4,
                        "pcie_width_current": 16,
                        "pcie_width_max": 16,
                        "health": {"status": "ok", "detail": ""},
                        "mining_enabled": True,
                        "mining_active": True,
                        "hashrate_hs": 1e12,
                        "accepted_shares": 10,
                        "rejected_shares": 0,
                    }
                )
            core.heartbeat(
                host_id,
                {
                    "hostname": host_id,
                    "agent_version": "pg-test",
                    "cpu_model": "Synthetic EPYC",
                    "cpu_threads": 192,
                    "memory_total_mb": 262144,
                    "disk_total_gb": 4000,
                    "disk_free_gb": 3800,
                    "network": {"tailscale_ip": "100.64.0.1"},
                    "instances": [],
                    "gpus": gpus,
                },
            )

        overview = core.overview()
        self.assertIsInstance(overview["available_groups"][0]["aggregate_vram_mb"], int)
        json.dumps(overview, sort_keys=True)

        ssh_key = "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAITestKeyForUnitTestsOnly test@coresome"
        latencies: list[float] = []
        results: list[tuple[bool, float, str]] = []

        def allocate(index: int) -> None:
            started = time.monotonic()
            try:
                core.scheduler.create_instance(
                    {
                        "name": f"pg-load-{index:03d}",
                        "owner": "customer:pg-load",
                        "image": "coresome/cuda:test",
                        "gpu_count": 1,
                        "vcpus": 4,
                        "memory_mb": 8192,
                        "disk_gb": 20,
                        "ssh_public_key": ssh_key,
                        "idempotency_key": f"pg-load-{index:03d}",
                    }
                )
                result = (True, (time.monotonic() - started) * 1000, "")
            except Exception as error:
                result = (
                    False,
                    (time.monotonic() - started) * 1000,
                    type(error).__name__ + ":" + str(error)[:100],
                )
            results.append(result)

        with concurrent.futures.ThreadPoolExecutor(max_workers=32) as executor:
            list(executor.map(allocate, range(100)))
        latencies = sorted(item[1] for item in results)
        successes = [item for item in results if item[0]]
        no_capacity = [item for item in results if not item[0] and item[2].startswith("NoCapacityError:")]
        failure_types: dict[str, int] = {}
        for item in results:
            if not item[0]:
                failure_types[item[2]] = failure_types.get(item[2], 0) + 1
        self.assertEqual(len(successes), 70, failure_types)
        self.assertEqual(len(no_capacity), 30)
        p95 = latencies[max(0, math.ceil(len(latencies) * 0.95) - 1)]
        connection = database.connect()
        try:
            claims = connection.execute(
                "SELECT count(*) AS claims, count(DISTINCT gpu_uuid) AS unique_gpus FROM gpu_claims"
            ).fetchone()
            self.assertEqual(int(claims["claims"]), 70)
            self.assertEqual(int(claims["unique_gpus"]), 70)
            overcommit = connection.execute(
                "SELECT count(*) AS c FROM (SELECT gpu_uuid FROM gpu_claims GROUP BY gpu_uuid HAVING count(*) > 1)"
            ).fetchone()["c"]
            self.assertEqual(int(overcommit), 0)
        finally:
            connection.close()
        self.assertGreater(p95, 0)
    def test_phase17_atomic_fixed_resources_and_disk_reserve(self) -> None:
        from coresome.included_resources import GIB
        from coresome.scheduler import ConflictError, NoCapacityError, SchedulingError

        database = self._db("control")
        database.migrate()
        timestamp = "2026-01-01T00:00:00+00:00"
        control = Orchestrator(database, {
            "included_resources_effective_at": timestamp,
            "host_disk_reserve_gb": 0,
            "heartbeat_timeout_s": 120,
        })
        host = "phase17-test"
        token, _ = control.create_enrollment_token(host, host, "local test")
        control.complete_enrollment(
            host_id=host, token=token, cert_fingerprint="a" * 64, cert_pem="test",
        )
        uuids = [f"GPU-{index:08x}-0000-0000-0000-000000000000" for index in range(6)]
        payload = {
            "cpu_threads": 64,
            "memory_total_mb": 160 * 1024,
            "disk_total_gb": 2000,
            "disk_free_gb": 2000,
            "gpus": [
                {"uuid": gpu, "pci_bus_id": f"0000:{index + 1:02x}:00.0",
                 "model": "NVIDIA GeForce RTX 5080", "vram_mb": 16303,
                 "health": {"status": "ok"}, "mining_enabled": True, "mining_active": True}
                for index, gpu in enumerate(uuids)
            ],
            "storage": {"workspace_filesystem": {
                "total_bytes": 2000 * GIB, "available_bytes": 2000 * GIB,
                "materialized_by_instance": {},
            }},
        }
        control.heartbeat(host, payload)

        def storage_budget() -> dict:
            return control.overview()["hosts"][0]["storage"]

        self.assertEqual(storage_budget()["included_workspace_gib_per_gpu"], 266)
        self.assertEqual(storage_budget()["mandatory_reserve_bytes"], 400 * GIB)

        def request(name: str, selected: list[str], disk: int) -> dict:
            return {
                "name": name, "owner": "customer:phase17", "image": "coresome/cuda:test",
                "gpu_uuids": selected, "gpu_count": len(selected), "vcpus": len(selected) * 8,
                "memory_mb": len(selected) * 16 * 1024, "storage_gb": disk,
                "included_resources_effective_at": timestamp,
                "ssh_public_key": "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAITestKeyForUnitTestsOnly test@coresome",
            }

        with self.assertRaises(SchedulingError):
            control.scheduler.create_instance(request("wrong CPU", uuids[:3], 798) | {"vcpus": 23})
        with self.assertRaises(NoCapacityError):
            control.scheduler.create_instance(request("wrong SSD", uuids[:3], 799))

        def allocate(name: str) -> dict | None:
            try:
                return control.scheduler.create_instance(request(name, uuids[:3], 798))
            except ConflictError:
                return None

        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as executor:
            winners = [item for item in executor.map(allocate, ["first", "second"]) if item]
        self.assertEqual(len(winners), 1)
        self.assertEqual(storage_budget()["workspace_outstanding_bytes"], 798 * GIB)
        # Once the heartbeat sees the backing blocks, the same reservation
        # consumes disk only once. The reserved quota remains unchanged.
        payload["storage"]["workspace_filesystem"] = {
            "total_bytes": 2000 * GIB, "available_bytes": 1202 * GIB,
            "materialized_by_instance": {winners[0]["id"]: 798 * GIB},
        }
        control.heartbeat(host, payload)
        self.assertEqual(storage_budget()["workspace_outstanding_bytes"], 0)
        self.assertEqual(storage_budget()["included_allocatable_bytes"], 802 * GIB)
        self.assertEqual(winners[0]["storage_bytes"], 798 * GIB)
        second = control.scheduler.create_instance(request("disjoint", uuids[3:], 801))
        self.assertEqual(second["gpu_count"], 3)
        self.assertEqual(storage_budget()["included_allocatable_bytes"], GIB)

    def test_phase171_whole_host_and_independent_cpu_reservations(self) -> None:
        from coresome.included_resources import GIB, RIG2_GPU_MODEL, SYSTEM_RAM_POLICY_KEY
        from coresome.scheduler import NoCapacityError, SchedulingError

        database = self._db("control")
        database.migrate()
        effective = "2026-01-01T00:00:00+00:00"
        control = Orchestrator(database, {
            "included_resources_effective_at": effective,
            "adaptive_cpu_effective_at": effective,
            "host_disk_reserve_gb": 0,
            "heartbeat_timeout_s": 120,
        })
        def enroll(host: str, prefix: int, vram_mb: int, count: int, ram_mb: int, model="Test GPU", **metrics) -> list[str]:
            token, _ = control.create_enrollment_token(host, host, "local test")
            control.complete_enrollment(
                host_id=host, token=token, cert_fingerprint=str(prefix) * 64, cert_pem="test",
            )
            uuids = [f"GPU-{prefix + 10 * index:08x}-0000-0000-0000-000000000000" for index in range(count)]
            control.heartbeat(host, {
                "cpu_threads": 48, "cpu_load_1m": 0.1, "memory_total_mb": ram_mb,
                "disk_total_gb": 2000, "disk_free_gb": 2000, **metrics,
                "gpus": [
                    {"uuid": gpu, "pci_bus_id": f"0000:{index + 1:02x}:00.0",
                     "model": model, "vram_mb": vram_mb, "health": {"status": "ok"},
                     "mining_enabled": True, "mining_active": True}
                    for index, gpu in enumerate(uuids)
                ],
                "storage": {"workspace_filesystem": {
                    "total_bytes": 2000 * GIB, "available_bytes": 2000 * GIB,
                    "materialized_by_instance": {},
                }},
            })
            return uuids

        def request(host, devices, cpu, memory, disk):
            return {
                "name": f"{host}-{devices[0]}", "owner": "customer:phase171",
                "image": "coresome/cuda:test", "preferred_host": host,
                "gpu_uuids": devices, "gpu_count": len(devices), "vcpus": cpu,
                "memory_mb": memory, "storage_gb": disk,
                "included_resources_effective_at": effective,
                "adaptive_cpu_effective_at": effective,
                "ssh_public_key": "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAITestKeyForUnitTestsOnly test@coresome",
            }

        # A legacy editor minimum must not override the new host entitlement.
        connection = database.connect()
        try:
            connection.execute("UPDATE standard_package_policy SET min_vcpus_per_gpu = 8")
        finally:
            connection.close()
        whole = enroll("whole", 1, 16303, 6, 128762)
        separate = enroll("separate", 2, 16303, 6, 128762)
        limited = enroll("ram-limit", 3, 24564, 5, 128658)
        all_six = control.scheduler.create_instance(request("whole", whole, 42, 98304, 1596))
        self.assertEqual(all_six["gpu_count"], 6)
        self.assertEqual(all_six["vcpus"], 42)
        with self.assertRaisesRegex(NoCapacityError, "insufficient RAM"):
            control.scheduler.create_instance(request("ram-limit", limited, 40, 122880, 1600))
        four = control.scheduler.create_instance(request("ram-limit", limited[:4], 32, 98304, 1280))
        self.assertEqual(four["memory_mb"], 98304)

        def allocate_one(device):
            for _ in range(10):
                host = next(item for item in control.overview()["hosts"] if item["host_id"] == "separate")
                disk = host["storage"]["included_workspace_gib_per_gpu"]
                self.assertEqual(host["storage"]["included_vcpus_per_gpu"], 7)
                try:
                    return control.scheduler.create_instance(request("separate", [device], 7, 16384, disk))
                except NoCapacityError as error:
                    if "Included SSD capacity changed" not in str(error):
                        raise
            self.fail("Concurrent SSD retries did not settle")

        with concurrent.futures.ThreadPoolExecutor(max_workers=6) as executor:
            independent = list(executor.map(allocate_one, separate))
        self.assertEqual(sum(row["vcpus"] for row in independent), 42)
        self.assertEqual({row["gpus"][0]["gpu_uuid"] for row in independent}, set(separate))
        self.assertTrue(all(row["memory_mb"] == 16384 for row in independent))

        # Four devices, seventeen genuinely free CPUs, and a misleading load
        # average. The two large quotes race for the same uncommitted surplus.
        pressure = dict(state="ready", utilization=41, iowait=0, cpu_some=0, io_full=0, memory_full=0)
        dynamic = enroll("dynamic", 5, 16303, 4, 128762, cpu_threads=36,
                         cpu_load_1m=55, cpu_pressure=pressure)
        def budget():
            return next(h["storage"] for h in control.overview()["hosts"] if h["host_id"] == "dynamic")
        self.assertEqual((budget()["free_vcpus"], budget()["included_vcpus_per_gpu"]), (17,4))
        def attempt(device):
            try:
                return control.scheduler.create_instance(request("dynamic", [device], 11, 16384, 400))
            except NoCapacityError:
                return None
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as executor:
            winners = [x for x in executor.map(attempt,dynamic[:2]) if x]
        self.assertEqual(len(winners), 1)
        self.assertEqual((budget()["reserved_vcpus"],budget()["free_vcpus"]), (11,6))
        for device in budget()["included_eligible_gpu_uuids"]:
            control.scheduler.create_instance(request("dynamic", [device], 2, 16384, 400))
        self.assertEqual((budget()["reserved_vcpus"],budget()["free_vcpus"]), (17,0))
        self.assertFalse(budget()["included_eligible_gpu_uuids"])

        rig2 = enroll("rig2", 4, 24564, 5, 128658, RIG2_GPU_MODEL)
        old_request = request("rig2", rig2, 40, 122880, 1600)
        with self.assertRaisesRegex(NoCapacityError, "insufficient RAM"):
            control.scheduler.create_instance(old_request)
        control.scheduler.config[SYSTEM_RAM_POLICY_KEY] = effective
        with self.assertRaisesRegex(NoCapacityError, "system RAM policy changed"):
            control.scheduler.create_instance(old_request)
        approved = old_request | {"memory_mb": 102400, SYSTEM_RAM_POLICY_KEY: effective}
        with self.assertRaisesRegex(SchedulingError, "match the host package"):
            control.scheduler.create_instance(approved | {"memory_mb": 102399})
        five = control.scheduler.create_instance(approved)
        self.assertEqual((five["gpu_count"], five["vcpus"], five["memory_mb"]), (5, 40, 102400))
        self.assertEqual(five["storage_bytes"], 1600 * GIB)

    def test_postgresql_concurrent_invitation_registration_is_atomic(self) -> None:
        url = self.databases["commercial"]
        config = {
            "database": url,
            "migrations_dir": str(ROOT / "commercial" / "migrations"),
            "static_dir": "/tmp/static",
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
            "location_labels": {"rig2": "Bistrita"},
            "launch_blockers": ["test"],
        }
        service = CommercialService(config, infra=FakeInfra())
        try:
            admin = service.create_user_direct(
                email="pg-invite-admin@example.test",
                display_name="PG Invite Admin",
                password="Owner-Test-Password-42!",
                role="admin",
                status="APPROVED",
                email_verified=True,
            )
            login = service.login(
                {
                    "email": "pg-invite-admin@example.test",
                    "password": "Owner-Test-Password-42!",
                }
            )
            connection = service._connection()
            try:
                connection.execute(
                    "UPDATE users SET mfa_enrolled_at = ? WHERE id = ?",
                    (time.time(), admin["id"]),
                )
            finally:
                connection.close()
            admin_auth = service.authenticate(login["session_token"])
            self.assertIsNotNone(admin_auth)
            campaign = service.admin_create_promotion_campaign(
                admin_auth,
                {
                    "name": "PostgreSQL concurrency campaign",
                    "credit_amount_usd": "10.00",
                    "enabled": True,
                },
            )
            service.admin_update_promotion_campaign(
                admin_auth,
                campaign["id"],
                {
                    "enabled": True,
                    "activation_scope": "RESTRICTED_BETA",
                    "confirm_activation": True,
                    "acknowledge_beta_limitations": True,
                    "confirm_credential_hygiene": True,
                },
            )
            invitation = service.admin_issue_promotion_batch(
                admin_auth,
                {
                    "campaign_id": campaign["id"],
                    "label": "PostgreSQL race",
                    "count": 1,
                },
            )["invitations"][0]
            catalog = service.public_legal_documents()
            versions = {
                item["slug"]: item["version"]
                for item in catalog["registration_requirements"]
            }

            def register(index: int) -> str:
                try:
                    service.register(
                        {
                            "email": f"pg-invite-race-{index}@example.test",
                            "display_name": f"PG Invite Race {index}",
                            "password": "Postgres-Race-Password-42!",
                            "confirm_password": "Postgres-Race-Password-42!",
                            "invite_code": invitation["invite_code"],
                            "accept_terms": True,
                            "acknowledge_privacy": True,
                            "terms_version": versions["terms"],
                            "privacy_version": versions["privacy"],
                        }
                    )
                    return "ok"
                except Exception as error:
                    return getattr(error, "code", type(error).__name__)

            with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
                outcomes = list(pool.map(register, range(2)))
            self.assertEqual(sorted(outcomes), ["INVITE_REQUIRED", "ok"])
            connection = service._connection()
            try:
                users = connection.execute(
                    "SELECT id, status, email_verified, approved_at FROM users "
                    "WHERE email LIKE 'pg-invite-race-%@example.test'"
                ).fetchall()
                self.assertEqual(len(users), 1)
                self.assertEqual(users[0]["status"], "APPROVED")
                self.assertEqual(int(users[0]["email_verified"]), 0)
                self.assertIsNotNone(users[0]["approved_at"])
                grant = connection.execute(
                    "SELECT user_id, invitation_hash FROM promotional_credit_grants "
                    "WHERE campaign_id = ?",
                    (campaign["id"],),
                ).fetchone()
                grant_count = connection.execute(
                    "SELECT count(*) FROM promotional_credit_grants WHERE campaign_id = ?",
                    (campaign["id"],),
                ).fetchone()[0]
                self.assertEqual(grant_count, 1)
                self.assertEqual(grant["user_id"], users[0]["id"])
                self.assertEqual(grant["invitation_hash"], invitation["invitation_id"])
                invitation_row = connection.execute(
                    "SELECT used_by FROM invitations WHERE code_hash = ?",
                    (invitation["invitation_id"],),
                ).fetchone()
                self.assertEqual(invitation_row["used_by"], users[0]["id"])
            finally:
                connection.close()
        finally:
            service.database.close()

    def test_postgresql_invited_account_reset_reissues_same_code_atomically(self) -> None:
        url = self.databases["commercial"]
        config = {
            "database": url,
            "migrations_dir": str(ROOT / "commercial" / "migrations"),
            "static_dir": "/tmp/static",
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
            "location_labels": {"rig2": "Bistrita"},
            "launch_blockers": ["test"],
        }
        service = CommercialService(config, infra=FakeInfra())
        try:
            admin = service.create_user_direct(
                email="pg-reset-admin@example.test",
                display_name="PG Reset Admin",
                password="Owner-Test-Password-42!",
                role="admin",
                status="APPROVED",
                email_verified=True,
            )
            login = service.login(
                {
                    "email": "pg-reset-admin@example.test",
                    "password": "Owner-Test-Password-42!",
                }
            )
            connection = service._connection()
            try:
                connection.execute(
                    "UPDATE users SET mfa_enrolled_at = ? WHERE id = ?",
                    (time.time(), admin["id"]),
                )
            finally:
                connection.close()
            admin_auth = service.authenticate(login["session_token"])
            self.assertIsNotNone(admin_auth)
            campaign = service.admin_create_promotion_campaign(
                admin_auth,
                {
                    "name": "PostgreSQL reset campaign",
                    "credit_amount_usd": "10.00",
                    "enabled": True,
                },
            )
            service.admin_update_promotion_campaign(
                admin_auth,
                campaign["id"],
                {
                    "enabled": True,
                    "activation_scope": "RESTRICTED_BETA",
                    "confirm_activation": True,
                    "acknowledge_beta_limitations": True,
                    "confirm_credential_hygiene": True,
                },
            )
            invitation = service.admin_issue_promotion_batch(
                admin_auth,
                {"campaign_id": campaign["id"], "label": "Reset race", "count": 1},
            )["invitations"][0]
            catalog = service.public_legal_documents()
            versions = {
                item["slug"]: item["version"]
                for item in catalog["registration_requirements"]
            }
            registration = {
                "email": "reset.target@example.test",
                "display_name": "Reset Target",
                "password": "Reset-Target-Password-42!",
                "confirm_password": "Reset-Target-Password-42!",
                "invite_code": invitation["invite_code"],
                "accept_terms": True,
                "acknowledge_privacy": True,
                "terms_version": versions["terms"],
                "privacy_version": versions["privacy"],
            }
            service.register(registration)
            connection = service._connection()
            try:
                old_user = connection.execute(
                    "SELECT id FROM users WHERE email = 'reset.target@example.test'"
                ).fetchone()
                old_user_id = str(old_user["id"])
                old_grant = connection.execute(
                    "SELECT id FROM promotional_credit_grants WHERE user_id = ?",
                    (old_user_id,),
                ).fetchone()
                old_grant_id = str(old_grant["id"])
            finally:
                connection.close()

            result = reset_invited_account(
                url,
                email=registration["email"],
                expected_invitation_prefix=token_hash(
                    invitation["invite_code"]
                )[:16],
                reason="Owner approved complete customer onboarding reset",
                operator_user_id=str(admin["id"]),
            )
            self.assertTrue(result["reset_completed"])
            self.assertEqual(result["revoked_grants"], [old_grant_id])
            self.assertEqual(int(result["reversed_units"]), 1_000_000_000)

            connection = service._connection()
            try:
                old_user = connection.execute(
                    "SELECT email, status, closed_at FROM users WHERE id = ?",
                    (old_user_id,),
                ).fetchone()
                self.assertTrue(str(old_user["email"]).startswith("deleted+"))
                self.assertEqual(old_user["status"], "SUSPENDED")
                self.assertIsNotNone(old_user["closed_at"])
                invitation_row = connection.execute(
                    "SELECT used_by, used_at FROM invitations WHERE code_hash = ?",
                    (invitation["invitation_id"],),
                ).fetchone()
                self.assertIsNone(invitation_row["used_by"])
                self.assertIsNone(invitation_row["used_at"])
                old_grant = connection.execute(
                    "SELECT revoked_at, (SELECT COALESCE(SUM(amount_units), 0) "
                    "FROM promotional_credit_ledger WHERE grant_id = ?) "
                    "FROM promotional_credit_grants WHERE id = ?",
                    (old_grant_id, old_grant_id),
                ).fetchone()
                self.assertIsNotNone(old_grant["revoked_at"])
                self.assertEqual(int(old_grant[1]), 0)
            finally:
                connection.close()

            service.register(registration)
            connection = service._connection()
            try:
                new_user = connection.execute(
                    "SELECT id, status, email_verified FROM users "
                    "WHERE email = 'reset.target@example.test'"
                ).fetchone()
                self.assertNotEqual(new_user["id"], old_user_id)
                self.assertEqual(new_user["status"], "APPROVED")
                self.assertEqual(int(new_user["email_verified"]), 0)
                grants = connection.execute(
                    "SELECT g.id, g.revoked_at, g.created_at, "
                    "COALESCE(SUM(l.amount_units), 0) AS balance "
                    "FROM promotional_credit_grants g "
                    "LEFT JOIN promotional_credit_ledger l ON l.grant_id = g.id "
                    "WHERE g.invitation_hash = ? "
                    "GROUP BY g.id, g.revoked_at, g.created_at "
                    "ORDER BY g.created_at",
                    (invitation["invitation_id"],),
                ).fetchall()
                self.assertEqual(len(grants), 2)
                self.assertEqual(int(grants[0]["balance"]), 0)
                self.assertIsNotNone(grants[0]["revoked_at"])
                self.assertEqual(int(grants[1]["balance"]), 1_000_000_000)
                self.assertIsNone(grants[1]["revoked_at"])
                used = connection.execute(
                    "SELECT used_by FROM invitations WHERE code_hash = ?",
                    (invitation["invitation_id"],),
                ).fetchone()
                self.assertEqual(used["used_by"], new_user["id"])
            finally:
                connection.close()
        finally:
            service.database.close()

    def test_owner_discovery_and_concurrent_public_requests(self) -> None:
        from test_discovery import owner_fixture, campaign
        from types import SimpleNamespace
        from commercial.gallery import manage, public
        from commercial.service import ServiceError
        from unittest.mock import patch
        config = {
            "database": self.databases["commercial"],
            "migrations_dir": str(ROOT / "commercial" / "migrations"),
            "public_origin": "https://coresome.eu", "registration_mode": "invite",
        }
        service = CommercialService(config, infra=FakeInfra())
        self._objects.append(service.database)
        password = secrets.token_urlsafe(27)+"3aA!"
        admin = service.create_user_direct(email="owner@example.test",display_name="Owner",password=password,
            role="admin",status="APPROVED",email_verified=True)
        auth = service.authenticate(service.login(dict(email=admin["email"],password=password))["session_token"])
        fixture = SimpleNamespace(service=service,admin=admin,admin_auth=auth)
        d = owner_fixture(fixture)
        campaign(fixture)
        with patch.object(service,"_now",return_value=time.time()-5):
            data = dict(name="Applicant",email="internal@example.test",**d.challenge("probe"))
        with concurrent.futures.ThreadPoolExecutor(4) as pool:
            outcomes = list(pool.map(lambda _:d.submit(data,"probe"),range(4)))
        self.assertTrue(all(x["accepted"] for x in outcomes))
        result = d.overview(auth,{})
        self.assertEqual(result["count"],1)
        rid = result["requests"][0]["id"]
        self.assertEqual(result["requests"][0]["duplicate_count"],3)
        self.assertEqual(result["totals"]["new"],1)
        d.process_link(dict(action="verify",code=d.links("early_verify",rid)["verify"]),"probe")
        body = dict(id=rid,action="approve",revision=2)
        def issue(_):
            try:
                return not d.review(auth,body).get("already_processed")
            except ServiceError as e:
                self.assertEqual(e.code,"STALE")
                return False
        with concurrent.futures.ThreadPoolExecutor(2) as pool:
            self.assertEqual(sum(pool.map(issue,range(2))),1)
        self.assertEqual(d.overview(auth,{})["sources"][0]["invitations"],1)
        self.assertEqual(service.transactional_email.process_due()["account_sent"],3)
        notices = [m for m in service.transactional_email._transport_override.messages
                   if m["Subject"] == "New verified Founding Beta request"]
        self.assertEqual(len(notices), 1)
        self.assertEqual(notices[0]["Reply-To"], data["email"])
        registration = dict(
            email=data["email"], display_name="Isolated beta",
            password=password, confirm_password=password, invite_code=d.invitation(rid),
            accept_terms=True, acknowledge_privacy=True,
            terms_version=service.config["billing"]["terms_version"],
            privacy_version=service.config["billing"]["privacy_version"],
        )
        self.assertTrue(service.register(registration)["pending_verification"])
        with d.transaction() as db:
            token = d.activation_token(db.execute("SELECT id FROM users WHERE email=?", (data["email"],)).fetchone()[0])
        with self.assertRaises(ServiceError):
            service.register(registration)
        with d.transaction() as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM promotional_credit_grants").fetchone()[0], 0)

        def activate(_):
            try:
                return service.verify_email({"token": token})["welcome_credit_usd"]
            except ServiceError as error:
                self.assertEqual(error.code, "INVALID_TOKEN")
                return 0
        with concurrent.futures.ThreadPoolExecutor(4) as pool:
            self.assertEqual(sum(pool.map(activate, range(4))), 10)
        with d.transaction() as db:
            ledger = db.execute("SELECT COUNT(*) AS n, SUM(amount_units) AS units FROM promotional_credit_ledger").fetchone()
            self.assertEqual((ledger["n"], ledger["units"]), (1, 1_000_000_000))
        d.review(auth,dict(id=rid,revision=3,action="withdrawn"))
        d.cleanup()
        self.assertEqual(d.overview(auth,{})["requests"][0]["state"],"withdrawn")
        manage(d,auth,dict(action="unpublish",slug="first-light",revision=0))
        self.assertNotIn("first-light", [p["slug"] for p in public(d)["projects"]])

    def test_commercial_service_and_revolut_financial_flow_on_postgresql(self) -> None:
        url = self.databases["commercial"]
        config = {
            "database": url,
            "migrations_dir": str(ROOT / "commercial" / "migrations"),
            "static_dir": "/tmp/static",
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
            "location_labels": {"rig2": "Bistrita"},
            "launch_blockers": ["test"],
        }
        service = CommercialService(config, infra=FakeInfra())
        try:
            service.create_user_direct(
                email="pg-admin@example.test",
                display_name="PG Admin",
                password="Owner-Test-Password-42!",
                role="admin",
                status="APPROVED",
                email_verified=True,
            )
            service.create_user_direct(
                email="pg-buyer@example.test",
                display_name="PG Buyer",
                password="Customer-A-Password-42!",
                role="customer",
                status="APPROVED",
                email_verified=True,
            )
            login = service.login(
                {"email": "pg-buyer@example.test", "password": "Customer-A-Password-42!"}
            )
            auth = service.authenticate(login["session_token"])
            self.assertIsNotNone(auth)
            service.billing.manual_adjust_real_credit(
                auth["user"]["id"],
                amount_usd="50.00",
                entry_type="ADMIN_ADJUSTMENT",
                reason="Fund isolated PostgreSQL integration test account",
                actor="isolated-postgres-test",
                idempotency_key="pg-runtime-fixture-credit",
            )
            self.assertEqual(service.billing_summary(auth)["balance_usd"], 50.0)
            key = service.add_ssh_key(
                auth,
                {
                    "name": "pg-key",
                    "public_key": "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAITestKeyForUnitTestsOnly test@coresome",
                },
            )
            offer = service.public_offers({"min_gpus": "3"})["offers"][0]
            quote = service.pricing_quote(offer["id"], "pytorch-cuda", gpu_count=1, storage_gb=20)
            deployment = service.deploy_instance(
                auth,
                {
                    "name": "pg-runtime",
                    "offer_id": offer["id"],
                    "template_id": "pytorch-cuda",
                    "gpu_count": 1,
                    "storage_gb": 20,
                    "ssh_key_id": key["id"],
                    "expected_pricing_version": quote["pricing_version"],
                    "expected_policy_version": quote["policy_version"],
                    "expected_hourly_usd": quote["totals"]["per_hour_usd"],
                },
                idempotency_key="pg-deploy-001",
            )
            self.assertTrue(deployment["id"].startswith("dep-"))
        finally:
            service.database.close()

        database = self._db("commercial")
        connection = database.connect()
        try:
            connection.execute(
                "UPDATE tax_policies SET treatment='PG_TEST_POLICY', status='APPROVED', "
                "approved_by='test', approved_at=1, updated_at=1 WHERE id='ro-draft-accountant-review'"
            )
        finally:
            connection.close()
        clock = [time.time() + 1]
        fake_revolut = FakeRevolut()
        fake_invoice = FakeInvoiceClient()
        billing_config = {
            "public_origin": "https://coresome.eu",
            "legal_company": copy.deepcopy(DEFAULTS["legal_company"]),
            "billing": {
                **copy.deepcopy(DEFAULTS["billing"]),
                "terms_version": "pg-test-terms",
                "privacy_version": "pg-test-privacy",
            },
            "payments": {
                **copy.deepcopy(DEFAULTS["payments"]),
                "enabled": True,
                "checkout_enabled": True,
                "secret_key_file": "unused",
                "webhook_secret_file": "unused",
                "api_base_url": "https://merchant.revolut.test",
            },
            "invoicing": {
                **copy.deepcopy(DEFAULTS["invoicing"]),
                "enabled": True,
                "fiscal_gate_approved": True,
                "username_file": "unused",
                "token_file": "unused",
            },
        }
        invoices = InvoiceProcessor(database, billing_config, client=fake_invoice, clock=lambda: clock[0])
        billing = BillingPlatform(
            database,
            billing_config,
            bnr=BNRService(
                database,
                fetcher=lambda _url: BNR_XML,
                clock=lambda: datetime(2026, 12, 20, 12, 0, tzinfo=timezone.utc),
            ),
            revolut=fake_revolut,
            invoices=invoices,
            clock=lambda: clock[0],
        )
        profile = {
            "account_type": "INDIVIDUAL",
            "full_name": "PG Buyer",
            "billing_email": "pg-buyer@example.test",
            "country_code": "RO",
            "region": "Bistrița-Năsăud",
            "city": "Bistrița",
            "postal_code": "420000",
            "address_line1": "Str. Test 1",
        }
        connection = database.connect()
        try:
            user_id = connection.execute(
                "SELECT id FROM users WHERE email='pg-buyer@example.test'"
            ).fetchone()["id"]
        finally:
            connection.close()
        order = billing.create_payment_order(
            str(user_id),
            {
                "credit_amount_usd": "50.00",
                "billing_profile": profile,
                "accept_terms": True,
                "acknowledge_privacy": True,
                "terms_version": "pg-test-terms",
                "privacy_version": "pg-test-privacy",
            },
            idempotency_key="pg-payment-001",
        )
        provider = fake_revolut.orders[order["provider_order_id"]]
        provider.update({"state": "completed", "outstanding_amount": 0})
        completed = billing.reconcile_order(order["id"])
        self.assertEqual(completed["status"], "COMPLETED")
        self.assertEqual(billing.invoices.process_due()["issued"], 1)
        summary = billing.wallet_summary(str(user_id))
        self.assertEqual(summary["balance_usd"], 100.0)
        self.assertEqual(len(summary["invoices"]), 1)

    def test_gateway_postgresql_one_time_grant(self) -> None:
        store = GatewayStore(
            self.databases["gateway"],
            str(ROOT / "gateway" / "migrations"),
        )
        self._objects.append(store.database)
        payload = {
            "authorization_id": "auth-pg",
            "user_id": "usr-pg",
            "session_hash": "session-hash",
            "deployment_id": "dep-pg",
            "infra_instance_id": "inst-pg",
            "workspace_path_id": "a" * 32,
            "tool": "terminal",
            "expires_at": time.time() + 3600,
        }
        code, _ = store.create_grant(payload, origin_role="workspace", connect_ttl_s=60)
        session = store.consume_grant(code, origin_role="workspace", session_max_s=3600)
        self.assertIsNotNone(store.authenticate_session(session["browser_token"]))
        with self.assertRaisesRegex(LookupError, "replayed"):
            store.consume_grant(code, origin_role="workspace", session_max_s=3600)

    def test_promotional_campaign_database_ceilings_are_concurrency_safe(self) -> None:
        database = self._db("commercial")
        database.migrate()
        dsn = self.databases["commercial"]
        now = time.time()

        admin = psycopg.connect(dsn)
        try:
            for index in range(3):
                admin.execute(
                    """
                    INSERT INTO users(
                        id, email, display_name, password_hash, role, status,
                        email_verified, created_at, updated_at
                    ) VALUES (%s, %s, %s, 'unused', 'customer', 'APPROVED', 1, %s, %s)
                    """,
                    (
                        f"usr-pg-promo-{index}",
                        f"pg-promo-{index}@example.test",
                        f"PG Promo {index}",
                        now,
                        now,
                    ),
                )
            admin.execute(
                """
                INSERT INTO promotion_campaigns(
                    id, name, notes, enabled, credit_units,
                    invitation_expires_days, credit_expires_days,
                    invitation_limit, redemption_limit, face_value_limit_units,
                    created_by, created_at, updated_at, enabled_at
                ) VALUES (
                    'pg-campaign-invites', 'PG bounded', '', 1, 1000000000,
                    30, 30, 2, 1, 2000000000,
                    'usr-pg-promo-0', %s, %s, %s
                )
                """,
                (now, now, now),
            )
            admin.execute(
                """
                INSERT INTO invitations(
                    code_hash, email, created_by, created_at, expires_at,
                    campaign_id, promo_credit_units, promo_valid_days
                ) VALUES ('pg-invite-0', NULL, 'usr-pg-promo-0', %s, %s,
                    'pg-campaign-invites', 1000000000, 30)
                """,
                (now, now + 30 * 86400),
            )
            admin.commit()
        finally:
            admin.close()

        barrier = threading.Barrier(2)

        def insert_invitation(index: int) -> str:
            connection = psycopg.connect(dsn)
            try:
                barrier.wait(timeout=10)
                connection.execute(
                    """
                    INSERT INTO invitations(
                        code_hash, email, created_by, created_at, expires_at,
                        campaign_id, promo_credit_units, promo_valid_days
                    ) VALUES (%s, NULL, 'usr-pg-promo-0', %s, %s,
                        'pg-campaign-invites', 1000000000, 30)
                    """,
                    (f"pg-race-invite-{index}", now, now + 30 * 86400),
                )
                connection.commit()
                return "ok"
            except psycopg.IntegrityError:
                connection.rollback()
                return "limit"
            finally:
                connection.close()

        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            invitation_outcomes = sorted(pool.map(insert_invitation, range(2)))
        self.assertEqual(invitation_outcomes, ["limit", "ok"])

        check = psycopg.connect(dsn)
        try:
            invitations = [
                row[0]
                for row in check.execute(
                    "SELECT code_hash FROM invitations WHERE campaign_id = 'pg-campaign-invites' ORDER BY code_hash"
                ).fetchall()
            ]
        finally:
            check.close()
        self.assertEqual(len(invitations), 2)

        barrier = threading.Barrier(2)

        def insert_grant(index: int) -> str:
            connection = psycopg.connect(dsn)
            try:
                barrier.wait(timeout=10)
                connection.execute(
                    """
                    INSERT INTO promotional_credit_grants(
                        id, user_id, invitation_hash, campaign_id,
                        initial_units, expires_at, created_at
                    ) VALUES (%s, %s, %s, 'pg-campaign-invites',
                        1000000000, %s, %s)
                    """,
                    (
                        f"pg-race-grant-{index}",
                        f"usr-pg-promo-{index}",
                        invitations[index],
                        now + 30 * 86400,
                        now,
                    ),
                )
                connection.commit()
                return "ok"
            except psycopg.IntegrityError:
                connection.rollback()
                return "limit"
            finally:
                connection.close()

        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            grant_outcomes = sorted(pool.map(insert_grant, range(2)))
        self.assertEqual(grant_outcomes, ["limit", "ok"])

        admin = psycopg.connect(dsn)
        try:
            totals = admin.execute(
                """
                SELECT count(*), COALESCE(SUM(initial_units), 0)
                FROM promotional_credit_grants
                WHERE campaign_id = 'pg-campaign-invites'
                """
            ).fetchone()
            self.assertEqual(totals, (1, 1000000000))
            self.assertEqual(
                admin.execute(
                    """
                    SELECT count(*) FROM pg_trigger
                    WHERE NOT tgisinternal AND tgname IN (
                        'promotion_campaign_limits_immutable',
                        'promotion_campaign_invitation_limit',
                        'promotion_campaign_redemption_limit'
                    )
                    """
                ).fetchone()[0],
                0,
            )
            admin.execute(
                """
                UPDATE promotion_campaigns
                SET invitation_limit = NULL, redemption_limit = NULL,
                    face_value_limit_units = NULL
                WHERE id = 'pg-campaign-invites'
                """
            )
            admin.execute(
                """
                INSERT INTO invitations(
                    code_hash, email, created_by, created_at, expires_at,
                    campaign_id, promo_credit_units, promo_valid_days
                )
                SELECT 'pg-unlimited-' || value, NULL, 'usr-pg-promo-0', %s, %s,
                       'pg-campaign-invites', 1000000000, 30
                FROM generate_series(1, 25) AS value
                """,
                (now, now + 30 * 86400),
            )
            self.assertEqual(
                admin.execute(
                    "SELECT count(*) FROM invitations WHERE campaign_id = 'pg-campaign-invites'"
                ).fetchone()[0],
                27,
            )
            admin.execute(
                "UPDATE promotion_campaigns SET enabled = 0 WHERE id = 'pg-campaign-invites'"
            )
            with self.assertRaises(psycopg.IntegrityError):
                admin.execute(
                    """
                    INSERT INTO promotional_credit_grants(
                        id, user_id, invitation_hash, campaign_id,
                        initial_units, expires_at, created_at
                    ) VALUES ('pg-disabled-grant', 'usr-pg-promo-2', %s,
                        'pg-campaign-invites', 1000000000, %s, %s)
                    """,
                    (invitations[1], now + 30 * 86400, now),
                )
        finally:
            admin.close()


    def test_founder_notification_event_capture_is_concurrency_safe_on_postgresql(self) -> None:
        database = self._db("commercial")
        database.migrate()
        config = {
            "public_origin": "https://coresome.eu",
            "email_delivery": {
                **copy.deepcopy(DEFAULTS["email_delivery"]),
                "enabled": True,
                "identity_config_dir": "/nonexistent-founder-test-identities",
            },
        }
        email = TransactionalEmailService(
            database, config, clock=lambda: 1_800_000_000
        )
        founder = FounderNotificationService(
            database, email, config, clock=lambda: 1_800_000_000
        )
        barrier = threading.Barrier(2)
        outcomes: list[bool] = []
        lock = threading.Lock()

        def capture() -> None:
            connection = database.connect()
            try:
                barrier.wait(timeout=10)
                with database.transaction(connection):
                    _event_id, inserted = founder._capture_event(
                        connection,
                        event_key="founder.concurrent.pg:one",
                        event_type="payment.refund",
                        category="refunds",
                        customer_user_id=None,
                        occurred_at=1_800_000_000,
                        subject="[Coresome] Confirmed refund — 1.00 USD",
                        payload={
                            "customer": {
                                "id": "usr-pg",
                                "name": "PG Customer",
                                "email": "pg@example.test",
                            },
                            "amount": "1.00",
                            "currency": "USD",
                        },
                        now=1_800_000_000,
                    )
                with lock:
                    outcomes.append(inserted)
            finally:
                connection.close()

        threads = [threading.Thread(target=capture) for _ in range(2)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertEqual(sorted(outcomes), [False, True])
        connection = database.connect()
        try:
            self.assertEqual(
                connection.execute(
                    "SELECT count(*) FROM founder_notification_events "
                    "WHERE event_key = 'founder.concurrent.pg:one'"
                ).fetchone()[0],
                1,
            )
            self.assertEqual(
                connection.execute(
                    "SELECT count(*) FROM transactional_email_outbox "
                    "WHERE delivery_kind = 'founder'"
                ).fetchone()[0],
                1,
            )
        finally:
            connection.close()


if __name__ == "__main__":
    unittest.main()
