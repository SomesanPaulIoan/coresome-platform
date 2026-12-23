#!/usr/bin/env python3
"""Decrypt, inspect, and live-start a backed-up control plane in isolation."""

from __future__ import annotations

import json
import os
import signal
import socket
import sqlite3
import ssl
import subprocess
import sys
import tarfile
import tempfile
import time
import urllib.request
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
BACKUP_KEY = Path(
    os.environ.get(
        "CORESOME_BACKUP_KEY",
        "/etc/coresome-backup/vps-config.key",
    )
)

INTEGRATION_TOKENS = {
    "commercial_token_file": "commercial.token",
    "gateway_token_file": "gateway.token",
    "model_cache_token_file": "model-cache.token",
}


def prepare_runtime_config(
    restored: Path, config: dict[str, object]
) -> dict[str, object]:
    """Point copied configuration at restored secrets and verify distinctness."""
    admin_token = (restored / "admin.token").read_text(encoding="utf-8").strip()
    if len(admin_token) < 32:
        raise RuntimeError("backup admin token is invalid")
    seen = {admin_token}
    for config_key, filename in INTEGRATION_TOKENS.items():
        if not config.get(config_key):
            continue
        token_path = restored / filename
        if not token_path.is_file():
            raise RuntimeError(f"backup is missing {filename}")
        token = token_path.read_text(encoding="utf-8").strip()
        if len(token) < 32:
            raise RuntimeError(f"backup {filename} is invalid")
        if token in seen:
            raise RuntimeError(
                f"backup {filename} is not distinct from another service token"
            )
        seen.add(token)
        config[config_key] = str(token_path)
    return config


def free_ports(count: int) -> list[int]:
    sockets: list[socket.socket] = []
    ports: list[int] = []
    try:
        for _ in range(count):
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.bind(("127.0.0.2", 0))
            ports.append(sock.getsockname()[1])
            sockets.append(sock)
        return ports
    finally:
        for sock in sockets:
            sock.close()


def verify_sqlite_database(
    path: Path, required_tables: set[str]
) -> tuple[dict[str, int], int]:
    if not path.is_file():
        raise SystemExit(f"restored database is missing: {path.name}")
    connection = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    try:
        integrity = connection.execute("PRAGMA integrity_check").fetchone()[0]
        if integrity != "ok":
            raise SystemExit(f"restored {path.name} integrity_check failed")
        foreign_key_errors = connection.execute(
            "PRAGMA foreign_key_check"
        ).fetchall()
        if foreign_key_errors:
            raise SystemExit(
                f"restored {path.name} has {len(foreign_key_errors)} foreign-key errors"
            )
        tables = {
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            ).fetchall()
        }
        missing = sorted(required_tables - tables)
        if missing:
            raise SystemExit(
                f"restored {path.name} is missing tables: {', '.join(missing)}"
            )
        counts = {
            table: int(
                connection.execute(
                    'SELECT count(*) FROM "' + table.replace('"', '""') + '"'
                ).fetchone()[0]
            )
            for table in sorted(required_tables)
        }
        return counts, len(foreign_key_errors)
    finally:
        connection.close()


def main() -> int:
    if len(sys.argv) != 2:
        raise SystemExit("usage: verify-control-plane-backup.py BACKUP")
    backup = Path(sys.argv[1])
    if not backup.is_file():
        raise SystemExit("backup file not found")
    with tempfile.TemporaryDirectory(prefix="coresome-restore-test.") as temporary:
        root = Path(temporary)
        os.chmod(root, 0o700)
        archive = root / "backup.tar.gz"
        decrypt = subprocess.run(
            [
                "gpg",
                "--batch",
                "--quiet",
                "--pinentry-mode",
                "loopback",
                "--passphrase-file",
                str(BACKUP_KEY),
                "--decrypt",
                "--output",
                str(archive),
                str(backup),
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=120,
            check=False,
        )
        if decrypt.returncode != 0:
            raise SystemExit("backup decryption failed")
        restored = root / "restored"
        restored.mkdir(mode=0o700)
        with tarfile.open(archive, "r:gz") as tar:
            for member in tar.getmembers():
                path = Path(member.name)
                if path.is_absolute() or ".." in path.parts or member.islnk() or member.issym():
                    raise SystemExit("backup contains an unsafe archive member")
            tar.extractall(restored, filter="data")

        manifest_path = restored / "manifest.json"
        manifest = (
            json.loads(manifest_path.read_text(encoding="utf-8"))
            if manifest_path.is_file()
            else {"format": "sqlite"}
        )
        backup_format = str(manifest.get("format", "sqlite"))
        postgres_session = None
        postgres_results: dict[str, object] | None = None
        if backup_format == "postgresql":
            sys.path.insert(0, str(ROOT / "scripts" / "phase5"))
            from verify_postgres_backup import IsolatedPostgresRestore

            postgres_session = IsolatedPostgresRestore()
            try:
                postgres_results = postgres_session.restore(restored, manifest)
            except BaseException:
                postgres_session.close()
                raise
            control_counts = {
                key: int(value)
                for key, value in postgres_results["control"]["metrics"].items()
            }
            commercial_counts = {
                key: value
                for key, value in postgres_results["commercial"]["metrics"].items()
            }
            gateway_counts = {
                key: int(value)
                for key, value in postgres_results["gateway"]["metrics"].items()
            }
            if control_counts["hosts"] < 1 or control_counts["gpus"] < 1:
                raise SystemExit(f"unexpected fleet state in PostgreSQL backup: {control_counts}")
            if int(commercial_counts["users"]) < 1:
                raise SystemExit("restored PostgreSQL commercial catalog is incomplete")
        elif backup_format == "sqlite":
            control_counts, _ = verify_sqlite_database(
                restored / "control.db",
                {"hosts", "gpus", "gpu_claims", "request_nonces"},
            )
            commercial_counts, _ = verify_sqlite_database(
                restored / "commercial.db",
                {
                    "users",
                    "pricing",
                    "templates",
                    "deployments",
                    "archive_simulated_credit_accounts",
                    "archive_simulated_billing_entries",
                    "real_credit_ledger",
                    "promotional_credit_ledger",
                },
            )
            gateway_counts, _ = verify_sqlite_database(
                restored / "gateway.db",
                {
                    "access_grants",
                    "browser_sessions",
                    "public_ssh_grants",
                    "public_ssh_leases",
                    "gateway_audit",
                },
            )
            if (
                control_counts["hosts"] < 1
                or control_counts["gpus"] < 1
                or control_counts["gpu_claims"] != 0
            ):
                raise SystemExit(f"unexpected fleet state in backup: {control_counts}")
            if commercial_counts["users"] < 1 or commercial_counts["pricing"] < 1:
                raise SystemExit("restored commercial catalog is incomplete")
        else:
            raise SystemExit(f"unsupported backup format: {backup_format}")

        for required in (
            "commercial/config.json",
            "commercial/control.token",
            "commercial/gateway-client.token",
            "commercial/gateway-inbound.token",
            "gateway/config.json",
            "gateway/commercial-call.token",
            "gateway/control-access.token",
            "gateway/inbound-service.token",
            "gateway/tls/access.key",
        ):
            if not (restored / required).is_file():
                raise SystemExit(f"backup is missing {required}")

        config = json.loads((restored / "config.json").read_text(encoding="utf-8"))
        token = (restored / "admin.token").read_text(encoding="utf-8").strip()
        try:
            prepare_runtime_config(restored, config)
        except RuntimeError as error:
            raise SystemExit(str(error)) from error
        agent_port, admin_port = free_ports(2)
        restored_releases = restored / "releases"
        restored_releases.mkdir(mode=0o700)
        config.update(
            {
                "agent_bind": "127.0.0.2",
                "agent_port": agent_port,
                "admin_bind": "127.0.0.2",
                "admin_port": admin_port,
                "database": str(restored / "control.db"),
                "migrations_dir": str(ROOT / "migrations"),
                "admin_html": str(ROOT / "coresome/admin.html"),
                "admin_token_file": str(restored / "admin.token"),
                "releases_dir": str(restored_releases),
                "replay_protection_required": True,
                "pki": {
                    name: str(restored / "pki" / filename)
                    for name, filename in {
                        "ca_cert": "ca.crt",
                        "ca_key": "ca.key",
                        "server_cert": "server.crt",
                        "server_key": "server.key",
                    }.items()
                },
            }
        )
        config_path = restored / "config.json"
        config_path.write_text(
            json.dumps(config, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        python_paths = [str(ROOT)]
        if (ROOT / "vendor").is_dir():
            python_paths.append(str(ROOT / "vendor"))
        environment = {
            **os.environ,
            "PYTHONPATH": os.pathsep.join(python_paths),
            "CORESOME_CONTROL_CONFIG": str(config_path),
        }
        if postgres_session is not None:
            environment["CORESOME_DATABASE_URL"] = postgres_session.control_dsn()
            environment.pop("CORESOME_DATABASE_URL_FILE", None)
        process = subprocess.Popen(
            [sys.executable, "-m", "coresome.control_plane"],
            cwd=ROOT,
            env=environment,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        try:
            try:
                context = ssl.create_default_context(
                    cafile=str(restored / "pki/ca.crt")
                )
                health_url = f"https://127.0.0.2:{admin_port}/healthz"
                deadline = time.monotonic() + 15
                while True:
                    if process.poll() is not None:
                        stderr = process.stderr.read().decode("utf-8", errors="replace")[-1000:]
                        raise SystemExit(f"restored controller exited early: {stderr}")
                    try:
                        with urllib.request.urlopen(
                            health_url, context=context, timeout=2
                        ) as response:
                            health = json.loads(response.read().decode("utf-8"))
                            if health.get("ok"):
                                break
                    except OSError:
                        if time.monotonic() >= deadline:
                            raise SystemExit("restored controller did not become healthy")
                        time.sleep(0.25)
                request = urllib.request.Request(
                    f"https://127.0.0.2:{admin_port}/api/v1/hosts",
                    headers={"Authorization": f"Bearer {token}"},
                )
                with urllib.request.urlopen(
                    request, context=context, timeout=5
                ) as response:
                    hosts = json.loads(response.read().decode("utf-8"))["hosts"]
                if len(hosts) != control_counts["hosts"]:
                    raise SystemExit(
                        "restored admin API host count differs from restored database"
                    )
            finally:
                process.send_signal(signal.SIGTERM)
                try:
                    process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=5)
        finally:
            if postgres_session is not None:
                postgres_session.close()
    if postgres_results is not None:
        summary = {
            "backup_format": "postgresql",
            "backup_integrity": "ok",
            "postgresql_integrity": "ok",
            "commercial_integrity": "ok",
            "gateway_integrity": "ok",
            "restored_hosts": control_counts["hosts"],
            "restored_gpus": control_counts["gpus"],
            "active_claims": control_counts["gpu_claims"],
            "restored_commercial_users": int(commercial_counts["users"]),
            "restored_gateway_grants": gateway_counts["access_grants"],
            "financial_reconciliation": {
                "archived_funding_account_rows": int(commercial_counts["archived_funding_account_rows"]),
                "archived_funding_account_total_usd": commercial_counts["archived_funding_account_total_usd"],
                "archived_funding_usage_rows": int(commercial_counts["archived_funding_usage_rows"]),
                "real_ledger_units": commercial_counts["real_ledger_units"],
                "promotional_ledger_entries": int(commercial_counts["promotional_ledger_entries"]),
            },
            "postgresql_services": postgres_results,
            "admin_api": "healthy",
        }
    else:
        summary = {
            "backup_format": "sqlite",
            "backup_integrity": "ok",
            "sqlite_integrity": "ok",
            "commercial_integrity": "ok",
            "gateway_integrity": "ok",
            "restored_hosts": control_counts["hosts"],
            "restored_gpus": control_counts["gpus"],
            "restored_commercial_users": commercial_counts["users"],
            "restored_gateway_grants": gateway_counts["access_grants"],
            "active_claims": 0,
            "admin_api": "healthy",
        }
    print(
        json.dumps(summary, sort_keys=True)
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
