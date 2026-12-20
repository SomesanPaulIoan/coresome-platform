#!/usr/bin/env python3
"""Deploy the Phase 5.2 control and commercial releases on the Coresome VPS.

The script is additive and rollback-aware: it applies reviewed PostgreSQL
migrations, installs immutable release directories, restarts only the two
Coresome application units, checks health and requires every Docker container
identity to remain unchanged. It never touches zle-prod, the Docker daemon,
Tailscale, Caddy, or the PostgreSQL container process.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import ssl
import subprocess
import time
import urllib.request


MIGRATIONS = (
    (
        "control",
        "coresome_control",
        "coresome_control_owner",
        "postgres:002_phase5_2_commercial_observations",
        "migrations/postgres/002_phase5_2_commercial_observations.sql",
    ),
    (
        "commercial",
        "coresome_commercial",
        "coresome_commercial_owner",
        "postgres:005_phase5_2_payment_hardening",
        "commercial/migrations/postgres/005_phase5_2_payment_hardening.sql",
    ),
    (
        "commercial",
        "coresome_commercial",
        "coresome_commercial_owner",
        "postgres:006_phase5_2_financial_monitoring",
        "commercial/migrations/postgres/006_phase5_2_financial_monitoring.sql",
    ),
)


def run(command: list[str], *, input_bytes: bytes | None = None, timeout: int = 120) -> subprocess.CompletedProcess[bytes]:
    completed = subprocess.run(
        command,
        input=input_bytes,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=timeout,
        check=False,
    )
    if completed.returncode != 0:
        raise RuntimeError(
            f"command failed ({completed.returncode}): {' '.join(command[:3])}"
        )
    return completed


def psql(database: str, sql: str, *, timeout: int = 60) -> str:
    completed = run(
        [
            "docker",
            "exec",
            "-i",
            "coresome-postgres",
            "psql",
            "-X",
            "-A",
            "-t",
            "-v",
            "ON_ERROR_STOP=1",
            "-U",
            "postgres",
            "-d",
            database,
        ],
        input_bytes=sql.encode("utf-8"),
        timeout=timeout,
    )
    return completed.stdout.decode("utf-8").strip()


def active_customer_work() -> dict[str, int]:
    output = psql(
        "coresome_control",
        """
        SELECT json_build_object(
            'gpu_claims', (SELECT count(*) FROM gpu_claims),
            'active_instances', (SELECT count(*) FROM instances WHERE status IN (
                'RESERVED','PROVISIONING','READY','STOPPING','STARTING','TERMINATING','INTERRUPTED'
            ))
        );
        """,
    )
    value = json.loads(output)
    return {key: int(count) for key, count in value.items()}


def apply_migrations(source: Path) -> list[dict[str, str]]:
    results: list[dict[str, str]] = []
    for component, database, owner, version, relative in MIGRATIONS:
        existing = psql(
            database,
            f"SELECT count(*) FROM schema_migrations WHERE version = '{version}';",
        )
        migration = source / relative
        if not migration.is_file():
            raise RuntimeError(f"required migration is missing: {relative}")
        if existing == "1":
            results.append(
                {"component": component, "version": version, "result": "already-applied"}
            )
            continue
        sql = migration.read_text(encoding="utf-8")
        escaped_version = version.replace("'", "''")
        wrapped = (
            "BEGIN;\n"
            f"SET LOCAL ROLE {owner};\n"
            + sql
            + "\n"
            + "INSERT INTO schema_migrations(version, applied_at) "
            + f"VALUES ('{escaped_version}', EXTRACT(EPOCH FROM NOW()));\n"
            + "COMMIT;\n"
        )
        psql(database, wrapped, timeout=180)
        if component == "control":
            psql(
                database,
                """
                BEGIN;
                SET LOCAL ROLE coresome_control_owner;
                GRANT SELECT, INSERT, UPDATE, DELETE
                  ON alert_commercial_observations TO coresome_control_app;
                COMMIT;
                """,
            )
        results.append(
            {"component": component, "version": version, "result": "applied"}
        )
    return results


def protected_docker_ids() -> dict[str, str]:
    raw = run(
        [
            "docker",
            "ps",
            "--format",
            '{{.Names}}={{.ID}}',
            "--filter",
            "name=zle-prod-",
            "--filter",
            "name=coresome-postgres",
        ]
    ).stdout.decode("utf-8")
    return dict(
        line.split("=", 1)
        for line in raw.splitlines()
        if "=" in line
    )


def install_release(
    source: Path,
    *,
    app_root: Path,
    release_id: str,
    service_user: str,
    component: str,
) -> dict[str, str]:
    current = app_root / "current"
    previous = current.resolve()
    if not previous.is_dir() or app_root / "releases" not in previous.parents:
        raise RuntimeError(f"{component} current symlink is not a managed release")
    release = app_root / "releases" / release_id
    if release.exists():
        raise RuntimeError(f"{component} release already exists: {release}")
    temporary = app_root / "releases" / f".{release_id}.{os.getpid()}"
    temporary.mkdir(parents=True, mode=0o750)
    try:
        include = ["commercial", "coresome", "migrations", "docs", "scripts"]
        if component == "control":
            include = ["coresome", "migrations", "docs", "scripts"]
        for name in include:
            shutil.copytree(
                source / name,
                temporary / name,
                ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".pytest_cache"),
            )
        if component == "commercial":
            shutil.copytree(source / "web" / "dist", temporary / "web" / "dist")
        import grp
        import pwd

        user = pwd.getpwnam(service_user)
        group = grp.getgrnam(service_user)
        for path in [temporary, *temporary.rglob("*")]:
            if path.is_dir():
                os.chmod(path, 0o750)
            else:
                os.chmod(path, 0o640)
            os.chown(path, 0, group.gr_gid)
        temporary.rename(release)
    except BaseException:
        shutil.rmtree(temporary, ignore_errors=True)
        raise
    current_next = app_root / "current.next"
    try:
        current_next.unlink()
    except FileNotFoundError:
        pass
    current_next.symlink_to(release)
    os.replace(current_next, current)
    return {"previous": str(previous), "release": str(release)}


def wait_health(url: str, timeout_s: float = 30.0) -> bool:
    context = ssl._create_unverified_context()
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(url, context=context, timeout=2) as response:
                if response.status == 200:
                    return True
        except Exception:
            time.sleep(0.5)
    return False


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--release-id", required=True)
    parser.add_argument("--backup-file", type=Path, required=True)
    parser.add_argument("--allow-active-work", action="store_true")
    args = parser.parse_args()
    if os.geteuid() != 0:
        raise SystemExit("run as root")
    if not args.release_id.replace("-", "").replace("_", "").replace(".", "").isalnum():
        raise SystemExit("release id is invalid")
    if not args.backup_file.is_file() or args.backup_file.stat().st_size < 1024:
        raise SystemExit("verified encrypted backup file is required")
    sidecar = Path(f"{args.backup_file}.sha256")
    if not sidecar.is_file():
        raise SystemExit("backup checksum sidecar is required")
    expected = sidecar.read_text(encoding="utf-8").split()[0]
    observed = hashlib.sha256(args.backup_file.read_bytes()).hexdigest()
    if observed != expected:
        raise SystemExit("backup checksum mismatch")
    work = active_customer_work()
    if any(work.values()) and not args.allow_active_work:
        raise SystemExit(f"active customer work exists: {work}")
    before_docker = protected_docker_ids()
    if len(before_docker) < 4:
        raise SystemExit("expected protected/PostgreSQL containers are missing")
    migrations = apply_migrations(args.source)

    control = install_release(
        args.source,
        app_root=Path("/opt/coresome"),
        release_id=args.release_id,
        service_user="coresome",
        component="control",
    )
    commercial = install_release(
        args.source,
        app_root=Path("/opt/coresome-commercial"),
        release_id=args.release_id,
        service_user="coresome-commercial",
        component="commercial",
    )

    def rollback(reason: str) -> None:
        for app_root, state, service in (
            (Path("/opt/coresome-commercial"), commercial, "coresome-commercial.service"),
            (Path("/opt/coresome"), control, "coresome-control-plane.service"),
        ):
            target = app_root / "current.rollback"
            try:
                target.unlink()
            except FileNotFoundError:
                pass
            target.symlink_to(state["previous"])
            os.replace(target, app_root / "current")
            subprocess.run(["systemctl", "restart", service], check=False)
        raise SystemExit(f"deployment rolled back: {reason}")

    subprocess.run(["systemctl", "restart", "coresome-control-plane.service"], check=True)
    if not wait_health("https://127.0.0.2:29444/healthz"):
        rollback("control_health")
    subprocess.run(["systemctl", "restart", "coresome-commercial.service"], check=True)
    if not wait_health("http://127.0.0.3:29480/healthz"):
        rollback("commercial_health")
    after_docker = protected_docker_ids()
    if after_docker != before_docker:
        rollback("docker_identity_changed")
    result = {
        "release_id": args.release_id,
        "completed_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "migrations": migrations,
        "control": control,
        "commercial": commercial,
        "protected_docker_ids_unchanged": True,
        "active_work_before": work,
        "backup_file": str(args.backup_file),
        "backup_sha256": observed,
    }
    evidence = Path(f"/var/backups/coresome/phase52-deploy-{args.release_id}.json")
    evidence.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    os.chmod(evidence, 0o600)
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
