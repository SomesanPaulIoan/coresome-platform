from __future__ import annotations

import importlib.util
import json
import sqlite3
import tarfile
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
VERIFY_SCRIPT = ROOT / "scripts" / "phase2a" / "verify-control-plane-backup.py"
EXPORT_SCRIPT = ROOT / "scripts" / "phase2a" / "export-control-plane-backup.py"


def load_verify_module():
    spec = importlib.util.spec_from_file_location(
        "verify_control_plane_backup", VERIFY_SCRIPT
    )
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def load_export_module():
    spec = importlib.util.spec_from_file_location(
        "export_control_plane_backup", EXPORT_SCRIPT
    )
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class BackupRestoreTests(unittest.TestCase):
    def test_export_includes_integration_tokens_and_verifier_rewrites_paths(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            config_root = root / "etc"
            pki = config_root / "pki"
            pki.mkdir(parents=True)
            database = root / "control.db"
            connection = sqlite3.connect(database)
            connection.execute("CREATE TABLE marker(value TEXT)")
            connection.close()
            commercial_db = root / "commercial.db"
            gateway_db = root / "gateway.db"
            for path in (commercial_db, gateway_db):
                connection = sqlite3.connect(path)
                connection.execute("CREATE TABLE marker(value TEXT)")
                connection.close()
            commercial_config = root / "etc-commercial"
            gateway_config = root / "etc-gateway"
            (gateway_config / "tls").mkdir(parents=True)
            commercial_config.mkdir(parents=True)
            (commercial_config / "config.json").write_text("{}", encoding="utf-8")
            (gateway_config / "config.json").write_text("{}", encoding="utf-8")
            for name in (
                "control.token",
                "model-cache-control.token",
                "gateway-client.token",
                "gateway-inbound.token",
                "control-ca.crt",
            ):
                (commercial_config / name).write_text("test", encoding="utf-8")
            for name in (
                "commercial-call.token",
                "control-access.token",
                "inbound-service.token",
                "control-ca.crt",
            ):
                (gateway_config / name).write_text("test", encoding="utf-8")
            for name in ("access.crt", "access.key"):
                (gateway_config / "tls" / name).write_text("test", encoding="utf-8")
            config = {
                "admin_token_file": "/etc/coresome/admin.token",
                "commercial_token_file": "/etc/coresome/commercial.token",
                "gateway_token_file": "/etc/coresome/gateway.token",
                "model_cache_token_file": "/etc/coresome/model-cache.token",
            }
            (config_root / "config.json").write_text(
                json.dumps(config), encoding="utf-8"
            )
            for name, secret in (
                ("admin.token", "a" * 48),
                ("commercial.token", "b" * 48),
                ("gateway.token", "c" * 48),
                ("model-cache.token", "d" * 48),
            ):
                (config_root / name).write_text(secret, encoding="utf-8")
            for name in ("ca.crt", "ca.key", "server.crt", "server.key"):
                (pki / name).write_text("test", encoding="utf-8")

            archive = root / "backup.tar.gz"
            exporter = load_export_module()
            exporter.SOURCE_DB = database
            exporter.COMMERCIAL_DB = commercial_db
            exporter.GATEWAY_DB = gateway_db
            exporter.CONFIG_ROOT = config_root
            exporter.COMMERCIAL_CONFIG_ROOT = commercial_config
            exporter.GATEWAY_CONFIG_ROOT = gateway_config
            with archive.open("wb") as stream:
                exporter.write_backup(stream)
            restored = root / "restored"
            restored.mkdir()
            with tarfile.open(archive, "r:gz") as tar:
                names = set(tar.getnames())
                tar.extractall(restored, filter="data")
            self.assertIn("commercial.token", names)
            self.assertIn("gateway.token", names)
            self.assertIn("model-cache.token", names)
            self.assertIn("commercial.db", names)
            self.assertIn("gateway.db", names)
            self.assertIn("commercial/config.json", names)
            self.assertIn("gateway/tls/access.key", names)

            restored_config = json.loads(
                (restored / "config.json").read_text(encoding="utf-8")
            )
            prepared = load_verify_module().prepare_runtime_config(
                restored, restored_config
            )
            self.assertEqual(
                prepared["commercial_token_file"],
                str(restored / "commercial.token"),
            )
            self.assertEqual(
                prepared["gateway_token_file"],
                str(restored / "gateway.token"),
            )
            self.assertEqual(
                prepared["model_cache_token_file"],
                str(restored / "model-cache.token"),
            )

    def test_restore_rejects_missing_integration_token(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            restored = Path(temporary)
            (restored / "admin.token").write_text("a" * 48, encoding="utf-8")
            with self.assertRaisesRegex(RuntimeError, "missing commercial.token"):
                load_verify_module().prepare_runtime_config(
                    restored,
                    {"commercial_token_file": "/etc/coresome/commercial.token"},
                )


if __name__ == "__main__":
    unittest.main()
