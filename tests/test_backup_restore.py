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
            exporter.CONFIG_ROOT = config_root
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
