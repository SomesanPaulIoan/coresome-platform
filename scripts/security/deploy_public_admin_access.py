#!/usr/bin/env python3
"""Deploy owner administration through the public Coresome HTTPS origin.

The script changes only the isolated commercial release, its runtime
configuration and the marker-delimited Coresome public Caddy routes. It
restarts only coresome-commercial.service, reloads Caddy gracefully and
verifies that unrelated containers, protected sites, finances and workloads
remain unchanged. The private Tailscale recovery listener is preserved.
"""

from __future__ import annotations

import argparse
import grp
import hashlib
import json
import os
import pwd
import re
import shutil
import ssl
import stat
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any


APP_ROOT = Path("/opt/coresome-commercial")
CURRENT = APP_ROOT / "current"
CONFIG_PATH = Path("/etc/coresome-commercial/config.json")
CADDY_FILE = Path("/root/zecelaexamene-app/Caddyfile")
GATEWAY_CONFIG = Path("/etc/coresome-gateway/config.json")
BACKUP_STATUS = Path("/var/lib/coresome/backup-status.json")
SERVICE = "coresome-commercial.service"
SERVICE_USER = "coresome-commercial"
CADDY_CONTAINER = "zle-prod-caddy-1"
HEALTH_URL = "http://127.0.0.3:29480/healthz"
LOCK_PATH = Path("/run/coresome-commercial-release.lock")
START_MARKER = "# BEGIN CORESOME EU DOMAIN INGRESS"
END_MARKER = "# END CORESOME EU DOMAIN INGRESS"
ADMIN_BLOCK_PATTERN = re.compile(
    r"^\s*@blocked path /admin\* /api/v1/admin\* /internal\*\s*$",
    re.MULTILINE,
)
INTERNAL_BLOCK_PATTERN = re.compile(
    r"^\s*@blocked path /internal\*\s*$", re.MULTILINE
)


def run(
    args: list[str],
    *,
    timeout: int = 120,
    input_text: str | None = None,
) -> str:
    completed = subprocess.run(
        args,
        input=input_text,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        timeout=timeout,
        check=False,
    )
    if completed.returncode != 0:
        detail = (completed.stderr or completed.stdout).strip().splitlines()[-1:]
        raise RuntimeError(
            f"command failed ({completed.returncode}): {' '.join(args[:3])}"
            + (f": {detail[0]}" if detail else "")
        )
    return completed.stdout.strip()


def psql(database: str, sql: str) -> str:
    return run(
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
        input_text=sql,
    )


def protected_docker_ids() -> list[str]:
    raw = run(
        [
            "docker",
            "ps",
            "-q",
            "--filter",
            "name=zle-prod-",
            "--filter",
            "name=coresome-postgres",
        ],
        timeout=30,
    )
    return sorted(raw.splitlines())


def caddy_identity() -> str:
    return run(
        [
            "docker",
            "inspect",
            "--format",
            "id={{.Id}} started_at={{.State.StartedAt}}",
            CADDY_CONTAINER,
        ]
    )


def financial_snapshot() -> dict[str, int]:
    tables = (
        "payment_orders",
        "payment_webhook_events",
        "real_credit_ledger",
        "promotional_credit_ledger",
        "promotional_credit_grants",
        "invoice_records",
        "invoice_collections",
    )
    values = {
        table: int(
            psql(
                "coresome_commercial",
                f"SELECT count(*) FROM {table};",
            )
        )
        for table in tables
    }
    values["paid_credit_units"] = int(
        psql(
            "coresome_commercial",
            "SELECT COALESCE(SUM(amount_units),0) FROM real_credit_ledger "
            "WHERE entry_type='CREDIT_PURCHASE';",
        )
    )
    values["paid_credit_net_units"] = int(
        psql(
            "coresome_commercial",
            "SELECT COALESCE(SUM(amount_units),0) FROM real_credit_ledger;",
        )
    )
    return values


def active_work_snapshot() -> dict[str, int]:
    return {
        "gpu_claims": int(
            psql("coresome_control", "SELECT count(*) FROM gpu_claims;")
        ),
        "active_instances": int(
            psql(
                "coresome_control",
                "SELECT count(*) FROM instances WHERE status IN "
                "('RESERVED','PROVISIONING','READY','STOPPING','STARTING',"
                "'TERMINATING','INTERRUPTED');",
            )
        ),
        "allocation_ports": int(
            psql("coresome_control", "SELECT count(*) FROM allocation_ports;")
        ),
    }


def verify_backup(path: Path) -> dict[str, Any]:
    if not path.is_file() or path.stat().st_size < 1024:
        raise RuntimeError("encrypted deployment backup is missing")
    sidecar = Path(f"{path}.sha256")
    if not sidecar.is_file():
        raise RuntimeError("encrypted deployment backup checksum is missing")
    expected = sidecar.read_text(encoding="utf-8").split()[0]
    observed = hashlib.sha256(path.read_bytes()).hexdigest()
    if observed != expected:
        raise RuntimeError("encrypted deployment backup checksum mismatch")
    status_path = BACKUP_STATUS
    if not status_path.is_file():
        raise RuntimeError("verified backup status summary is missing")
    status = json.loads(status_path.read_text(encoding="utf-8"))
    required = {
        "sha256": observed,
        "integrity": "ok",
        "restore_drill": "ok",
        "second_replica_verified": True,
        "active_claims": 0,
    }
    if any(status.get(key) != value for key, value in required.items()):
        raise RuntimeError("latest verified backup does not satisfy deployment gates")
    return {
        "file": path.name,
        "sha256": observed,
        "size_bytes": path.stat().st_size,
        "verified_at": status.get("completed_at"),
        "restore_drill": "ok",
        "second_replica_verified": True,
    }


def validate_config(config: dict[str, Any]) -> None:
    payments = config.get("payments") or {}
    invoicing = config.get("invoicing") or {}
    checks = {
        "payments_enabled": payments.get("enabled") is True,
        "checkout_enabled": payments.get("checkout_enabled") is True,
        "payment_secret_file": bool(payments.get("secret_key_file")),
        "webhook_secret_file": bool(payments.get("webhook_secret_file")),
        "production_webhook": payments.get("webhook_url")
        == "https://coresome.eu/api/v1/payments/revolut/webhook",
        "invoicing_enabled": invoicing.get("enabled") is True,
        "core_series": invoicing.get("series") == "CORE",
        "company_tax_id": str(invoicing.get("company_tax_id")) == "53193948",
        "collection_reconciliation": invoicing.get("record_collection") is True,
        "invitation_only": config.get("registration_mode") == "invite",
        "real_funding": config.get("funding_mode") in {None, "real"},
        "transactional_email": (config.get("email_delivery") or {}).get("enabled")
        is True,
    }
    failed = [name for name, passed in checks.items() if not passed]
    if failed:
        raise RuntimeError("production configuration invariant failed: " + ", ".join(failed))


def select_public_jupyter_origin(
    gateway_config: dict[str, Any], public_origin: str
) -> str:
    """Select the public, separate-origin Jupyter host from gateway config.

    The gateway keeps a private Tailscale ``jupyter_origin`` for internal
    routing. Public browser isolation is configured separately in
    ``jupyter_origins`` and must use a child hostname of the public Coresome
    domain so the public and Jupyter cookie scopes remain distinct.
    """
    public_host = (urllib.parse.urlsplit(public_origin).hostname or "").casefold()
    raw_origins = gateway_config.get("jupyter_origins") or []
    if not public_host or not isinstance(raw_origins, list):
        raise RuntimeError("public Jupyter origin configuration is missing")
    candidates: list[str] = []
    for raw in raw_origins:
        if not isinstance(raw, str):
            raise RuntimeError("public Jupyter origins must be strings")
        origin = raw.rstrip("/")
        parsed = urllib.parse.urlsplit(origin)
        host = (parsed.hostname or "").casefold()
        if (
            parsed.scheme != "https"
            or not host
            or host == public_host
            or not host.endswith("." + public_host)
        ):
            continue
        if origin not in candidates:
            candidates.append(origin)
    if len(candidates) != 1:
        raise RuntimeError(
            "exactly one public child-domain Jupyter origin is required"
        )
    return candidates[0]


def render_caddy_candidate(
    original: str, public_origin: str, jupyter_origin: str
) -> str:
    public_host = urllib.parse.urlsplit(public_origin).hostname or ""
    jupyter_host = urllib.parse.urlsplit(jupyter_origin).hostname or ""
    if not public_host or not jupyter_host:
        raise RuntimeError("public and Jupyter origins must include hostnames")
    start = original.find(START_MARKER)
    end = original.find(END_MARKER)
    if start < 0 or end < start:
        raise RuntimeError("Coresome domain Caddy markers are missing")
    end += len(END_MARKER)
    block = original[start:end]
    core_header = f"https://{public_host} {{"
    jupyter_header = f"https://{jupyter_host} {{"
    core_at = block.find(core_header)
    jupyter_at = block.find(jupyter_header, core_at + len(core_header))
    if core_at < 0 or jupyter_at < 0:
        raise RuntimeError("Coresome domain site blocks are incomplete")
    core = block[core_at:jupyter_at]
    jupyter_block = block[jupyter_at:]
    if ADMIN_BLOCK_PATTERN.search(core):
        core = ADMIN_BLOCK_PATTERN.sub("\t@blocked path /internal*", core, count=1)
    elif not INTERNAL_BLOCK_PATTERN.search(core):
        raise RuntimeError("core site block has no recognized blocked-path rule")
    if not ADMIN_BLOCK_PATTERN.search(jupyter_block):
        raise RuntimeError("Jupyter origin must continue blocking administration paths")
    return original[:start] + block[:core_at] + core + jupyter_block + original[end:]


def install_release(source: Path, release_id: str) -> dict[str, str]:
    previous = CURRENT.resolve()
    if APP_ROOT / "releases" not in previous.parents:
        raise RuntimeError("current commercial symlink is not managed")
    release = APP_ROOT / "releases" / release_id
    if release.exists():
        raise RuntimeError(f"commercial release already exists: {release}")
    temporary = APP_ROOT / "releases" / f".{release_id}.{os.getpid()}"
    temporary.mkdir(parents=True, mode=0o750)
    try:
        for name in ("commercial", "coresome", "migrations", "docs", "scripts"):
            shutil.copytree(
                source / name,
                temporary / name,
                ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".pytest_cache"),
            )
        shutil.copytree(source / "web" / "dist", temporary / "web" / "dist")
        group = grp.getgrnam(SERVICE_USER)
        pwd.getpwnam(SERVICE_USER)
        for path in [temporary, *temporary.rglob("*")]:
            os.chmod(path, 0o750 if path.is_dir() else 0o640)
            os.chown(path, 0, group.gr_gid)
        temporary.rename(release)
    except BaseException:
        shutil.rmtree(temporary, ignore_errors=True)
        raise
    replacement = APP_ROOT / "current.next"
    replacement.unlink(missing_ok=True)
    replacement.symlink_to(release)
    os.replace(replacement, CURRENT)
    return {"previous": str(previous), "release": str(release)}


def switch_release(target: str) -> None:
    replacement = APP_ROOT / "current.rollback"
    replacement.unlink(missing_ok=True)
    replacement.symlink_to(target)
    os.replace(replacement, CURRENT)


def write_config_atomic(config_path: Path, payload: dict[str, Any]) -> None:
    metadata = config_path.stat()
    temporary = config_path.with_name(f".{config_path.name}.{os.getpid()}")
    temporary.write_text(
        json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    os.chmod(temporary, stat.S_IMODE(metadata.st_mode))
    os.chown(temporary, metadata.st_uid, metadata.st_gid)
    os.replace(temporary, config_path)


def write_caddy_in_place(path: Path, content: str) -> None:
    data = content.encode("utf-8")
    with path.open("r+b") as output:
        output.seek(0)
        output.write(data)
        output.truncate()
        output.flush()
        os.fsync(output.fileno())


def validate_caddy(candidate: str) -> None:
    run(
        [
            "docker",
            "exec",
            "-i",
            CADDY_CONTAINER,
            "caddy",
            "validate",
            "--config",
            "/dev/stdin",
            "--adapter",
            "caddyfile",
        ],
        input_text=candidate,
    )


def reload_caddy() -> None:
    run(
        [
            "docker",
            "exec",
            CADDY_CONTAINER,
            "caddy",
            "reload",
            "--config",
            "/etc/caddy/Caddyfile",
            "--adapter",
            "caddyfile",
            "--force",
        ]
    )


def service_is_active() -> bool:
    completed = subprocess.run(
        ["systemctl", "is-active", "--quiet", SERVICE],
        check=False,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    return completed.returncode == 0


def wait_health(timeout: float = 30) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(HEALTH_URL, timeout=2) as response:
                if response.status == 200 and json.loads(response.read()).get("ok"):
                    return
        except Exception:
            time.sleep(0.5)
    raise RuntimeError("commercial service health check failed")


def fetch_status(
    url: str,
    *,
    method: str = "GET",
    insecure: bool = False,
) -> tuple[int, bytes, str]:
    request = urllib.request.Request(
        url,
        method=method,
        data=b"{}" if method == "POST" else None,
        headers={
            "User-Agent": "CoresomePublicAdminVerifier/1.0",
            "Content-Type": "application/json" if method == "POST" else "",
        },
    )
    context = ssl._create_unverified_context() if insecure else None
    try:
        with urllib.request.urlopen(request, timeout=15, context=context) as response:
            return response.status, response.read(), response.headers.get("Content-Type", "")
    except urllib.error.HTTPError as error:
        return error.code, error.read(), error.headers.get("Content-Type", "")


def verify_public_routes(public_origin: str, jupyter_origin: str) -> dict[str, Any]:
    checks: dict[str, Any] = {}
    for path in ("/", "/docs", "/admin"):
        status, body, content_type = fetch_status(public_origin + path)
        if status != 200 or "text/html" not in content_type or b"Coresome" not in body:
            raise RuntimeError(f"public page verification failed: {path} ({status})")
        checks[path] = {"status": status, "html": True}
    for path in ("/api/v1/admin/overview", "/api/v1/admin/financial/overview"):
        status, body, _ = fetch_status(public_origin + path)
        payload = json.loads(body.decode("utf-8"))
        if status != 401 or payload.get("error") != "AUTH_REQUIRED":
            raise RuntimeError(
                f"unauthenticated admin API did not fail closed: {path} ({status})"
            )
        checks[path] = {"status": status, "error": payload["error"]}
    status, body, _ = fetch_status(
        public_origin + "/api/v1/admin/mfa/step-up", method="POST"
    )
    payload = json.loads(body.decode("utf-8"))
    if status != 401 or payload.get("error") != "AUTH_REQUIRED":
        raise RuntimeError("unauthenticated MFA step-up did not fail closed")
    checks["/api/v1/admin/mfa/step-up"] = {
        "status": status,
        "error": payload["error"],
    }
    for path in ("/internal/v1/workspace/authorize", "/internal/status"):
        status, _, _ = fetch_status(public_origin + path)
        if status != 404:
            raise RuntimeError(f"internal route is publicly reachable: {path} ({status})")
        checks[path] = {"status": status}
    for path in ("/admin", "/api/v1/admin/overview"):
        status, _, _ = fetch_status(jupyter_origin + path)
        if status != 404:
            raise RuntimeError(f"Jupyter origin exposes admin path: {path} ({status})")
        checks["jupyter" + path] = {"status": status}
    legacy_status, _, _ = fetch_status(
        "https://31.97.46.227:8443/admin", insecure=True
    )
    if legacy_status != 404:
        raise RuntimeError(
            f"legacy IP origin exposes administration ({legacy_status})"
        )
    checks["legacy_ip_admin"] = {"status": legacy_status}
    for url in (
        "https://coresome.eu/api/v1/public/status",
        "https://zecelaexamene.ro/",
        "https://zecelainfo.ro/",
    ):
        status, body, _ = fetch_status(url)
        if status != 200:
            raise RuntimeError(f"protected endpoint failed: {url} ({status})")
        checks[url] = {"status": status, "bytes": len(body)}
    return checks


def verify_release_configuration() -> None:
    script = """
from commercial.config import load_config
c = load_config('/etc/coresome-commercial/config.json')
assert c['admin_origin'] == c['public_origin']
assert c['mfa_cookie']
assert 60 <= int(c['admin_sensitive_mfa_ttl_s']) <= 3600
assert 1 <= int(c['admin_write_rate_limit_per_minute']) <= 6000
print('PUBLIC_ADMIN_CONFIG_OK')
"""
    run(
        [
            "env",
            f"PYTHONPATH={APP_ROOT / 'current'}",
            "python3",
            "-c",
            script,
        ]
    )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--release-id", required=True)
    parser.add_argument("--backup-file", type=Path, required=True)
    args = parser.parse_args()
    if os.geteuid() != 0:
        raise SystemExit("run as root on the Coresome VPS")
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,80}", args.release_id):
        raise SystemExit("invalid release id")
    for required in (
        args.source / "commercial",
        args.source / "coresome",
        args.source / "migrations",
        args.source / "web" / "dist" / "index.html",
        CONFIG_PATH,
        CADDY_FILE,
        GATEWAY_CONFIG,
    ):
        if not required.exists():
            raise SystemExit(f"required deployment input is missing: {required}")
    lock_handle = LOCK_PATH.open("a+")
    try:
        import fcntl

        fcntl.flock(lock_handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError as error:
        lock_handle.close()
        raise SystemExit("another commercial release deployment is active") from error

    backup = verify_backup(args.backup_file)
    config = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    validate_config(config)
    public_origin = str(config["public_origin"]).rstrip("/")
    gateway_config = json.loads(GATEWAY_CONFIG.read_text(encoding="utf-8"))
    jupyter_origin = select_public_jupyter_origin(
        gateway_config, public_origin
    )
    if not public_origin.startswith("https://"):
        raise SystemExit("public origin must use HTTPS")
    updated_config = dict(config)
    updated_config["admin_origin"] = public_origin
    old_caddy = CADDY_FILE.read_text(encoding="utf-8")
    new_caddy = render_caddy_candidate(
        old_caddy, public_origin, jupyter_origin
    )
    caddy_changed = new_caddy != old_caddy
    if caddy_changed:
        validate_caddy(new_caddy)

    before_ids = protected_docker_ids()
    if len(before_ids) < 4:
        raise SystemExit("protected or PostgreSQL containers are missing")
    before_caddy = caddy_identity()
    before_finance = financial_snapshot()
    before_work = active_work_snapshot()
    if not service_is_active():
        raise SystemExit("commercial service is not active before deployment")

    timestamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    backup_dir = Path("/var/backups/coresome-commercial") / (
        f"public-admin-{args.release_id}-{timestamp}"
    )
    backup_dir.mkdir(mode=0o700, parents=True)
    shutil.copy2(CONFIG_PATH, backup_dir / "config.json")
    shutil.copy2(CADDY_FILE, backup_dir / "Caddyfile")

    release = install_release(args.source, args.release_id)
    config_changed = updated_config != config
    caddy_applied = False
    service_restarted = False
    try:
        if config_changed:
            write_config_atomic(CONFIG_PATH, updated_config)
        run(["systemctl", "restart", SERVICE], timeout=60)
        service_restarted = True
        wait_health()
        verify_release_configuration()
        if caddy_changed:
            write_caddy_in_place(CADDY_FILE, new_caddy)
            caddy_applied = True
            reload_caddy()
        public_checks = verify_public_routes(public_origin, jupyter_origin)
        if protected_docker_ids() != before_ids:
            raise RuntimeError("protected container identities changed")
        if caddy_identity() != before_caddy:
            raise RuntimeError("Caddy container identity changed")
        after_finance = financial_snapshot()
        if after_finance != before_finance:
            raise RuntimeError("financial snapshot changed during deployment")
        after_work = active_work_snapshot()
        if after_work != before_work:
            raise RuntimeError("active workload state changed during deployment")
        result = {
            "release_id": args.release_id,
            "completed_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "release": release,
            "backup": backup,
            "public_admin_origin": public_origin,
            "private_recovery_paths_preserved": True,
            "config_updated": config_changed,
            "caddy_updated": caddy_changed,
            "services_restarted": [SERVICE] if service_restarted else [],
            "caddy_reloaded": caddy_changed,
            "protected_container_identities_unchanged": True,
            "financial_snapshot_unchanged": True,
            "active_work_unchanged": True,
            "public_checks": public_checks,
        }
        evidence = backup_dir / "deployment.json"
        evidence.write_text(
            json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8"
        )
        os.chmod(evidence, 0o600)
        print(json.dumps(result, sort_keys=True))
        return 0
    except BaseException:
        if caddy_applied:
            write_caddy_in_place(CADDY_FILE, old_caddy)
            subprocess.run(
                [
                    "docker",
                    "exec",
                    CADDY_CONTAINER,
                    "caddy",
                    "reload",
                    "--config",
                    "/etc/caddy/Caddyfile",
                    "--adapter",
                    "caddyfile",
                    "--force",
                ],
                check=False,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        if config_changed:
            write_config_atomic(CONFIG_PATH, config)
        switch_release(release["previous"])
        if service_restarted:
            subprocess.run(
                ["systemctl", "restart", SERVICE],
                check=False,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            try:
                wait_health()
            except Exception:
                pass
        raise
    finally:
        try:
            import fcntl

            fcntl.flock(lock_handle.fileno(), fcntl.LOCK_UN)
        finally:
            lock_handle.close()


if __name__ == "__main__":
    raise SystemExit(main())
