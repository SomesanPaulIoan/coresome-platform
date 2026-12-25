#!/usr/bin/env python3
"""Two-account Phase 3D public SSH acceptance over the real Internet.

The script creates approved invitation-only accounts, registers customer
keys, deploys real GPUs, and exercises the public 31.97.46.227:2222 ingress
from the ordinary Internet path on Rig 2. It records only non-secret
metadata, checksums, timings, and statuses, and always terminates temporary
deployments during cleanup.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import secrets
import shlex
import socket
import subprocess
import sys
import tempfile
import time
import urllib.parse
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.phase3c_live_validation import (  # noqa: E402
    BASE,
    RTX_4090,
    Account,
    configuration,
    quote,
    terminate,
    wait_for_status,
)


PUBLIC_HOST = "31.97.46.227"
PUBLIC_PORT = 2222
ACTIVE_STATUSES = {
    "REQUESTING",
    "PROVISIONING",
    "READY",
    "STOPPING",
    "STOPPED",
    "STARTING",
    "TERMINATING",
    "INTERRUPTED",
}


def run(
    args: list[str],
    *,
    input_text: str | None = None,
    timeout: float = 60,
    check: bool = False,
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        args,
        input=input_text,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        timeout=timeout,
        check=check,
    )


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def write_pattern_file(path: Path, size_mib: int, seed: bytes) -> str:
    unit = hashlib.sha256(seed).digest() * 2048  # 64 KiB
    remaining = size_mib * 1024 * 1024
    with path.open("wb") as stream:
        while remaining:
            block = unit[: min(len(unit), remaining)]
            stream.write(block)
            remaining -= len(block)
    return sha256_file(path)


def ssh_common_options(key: Path, known_hosts: Path) -> list[str]:
    return [
        "-F",
        "/dev/null",
        "-o",
        "BatchMode=yes",
        "-o",
        "IdentitiesOnly=yes",
        "-o",
        "PreferredAuthentications=publickey",
        "-o",
        "PasswordAuthentication=no",
        "-o",
        "KbdInteractiveAuthentication=no",
        "-o",
        "StrictHostKeyChecking=yes",
        "-o",
        f"UserKnownHostsFile={known_hosts}",
        "-o",
        "GlobalKnownHostsFile=/dev/null",
        "-o",
        "ConnectTimeout=8",
        "-i",
        str(key),
    ]


def ssh_argv(
    key: Path,
    known_hosts: Path,
    route: str,
    command: str,
    *,
    pty: bool = False,
    extra: list[str] | None = None,
) -> list[str]:
    args = ["ssh", *ssh_common_options(key, known_hosts)]
    if pty:
        args.append("-tt")
    args.extend(extra or [])
    args.extend(
        [
            "-p",
            str(PUBLIC_PORT),
            f"{route}@{PUBLIC_HOST}",
            command,
        ]
    )
    return args


def ssh_run(
    key: Path,
    known_hosts: Path,
    route: str,
    command: str,
    *,
    pty: bool = False,
    timeout: float = 60,
    extra: list[str] | None = None,
) -> subprocess.CompletedProcess[str]:
    return run(
        ssh_argv(
            key, known_hosts, route, command, pty=pty, extra=extra
        ),
        timeout=timeout,
    )


def assert_ssh_ok(
    key: Path,
    known_hosts: Path,
    route: str,
    command: str,
    *,
    pty: bool = False,
    timeout: float = 60,
    extra: list[str] | None = None,
) -> str:
    completed = ssh_run(
        key,
        known_hosts,
        route,
        command,
        pty=pty,
        timeout=timeout,
        extra=extra,
    )
    if completed.returncode != 0:
        raise RuntimeError(
            "public SSH command failed "
            f"rc={completed.returncode} stderr={completed.stderr[-300:]!r}"
        )
    return completed.stdout


def wait_process_exit(
    process: subprocess.Popen[str], timeout: float = 20
) -> tuple[bool, int | None]:
    try:
        process.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        process.terminate()
        try:
            process.wait(timeout=3)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=3)
        return False, process.returncode
    return True, process.returncode


def wait_for_restart(
    account: Account, deployment_id: str, timeout: float = 300
) -> dict[str, Any]:
    deadline = time.monotonic() + timeout
    saw_transition = False
    last: dict[str, Any] = {}
    while time.monotonic() < deadline:
        status, payload, _ = account.request(
            "GET",
            f"/api/v1/instances/{urllib.parse.quote(deployment_id)}",
        )
        if status != 200:
            raise RuntimeError("instance poll failed during Restart")
        last = payload
        current = payload.get("status")
        if current != "READY":
            saw_transition = True
        if saw_transition and current == "READY":
            return payload
        if current in {"FAILED", "TERMINATED"}:
            raise RuntimeError(
                f"Restart entered {current}: {payload.get('status_reason')}"
            )
        time.sleep(2)
    raise TimeoutError(f"Restart did not return READY; last={last.get('status')}")


REMOTE_ADMIN_SCRIPT = r'''
import http.cookiejar
import json
import sys
import urllib.error
import urllib.parse
import urllib.request

request = json.load(sys.stdin)
base = "http://127.0.0.3:29480"
origin = "http://100.119.169.43:8443"
jar = http.cookiejar.CookieJar()
opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))

def call(method, path, body=None, authenticated=True):
    headers = {"Accept": "application/json", "Origin": origin}
    if authenticated:
        headers["X-CSRF-Token"] = next(
            (cookie.value for cookie in jar if cookie.name == "coresome_csrf"), ""
        )
    data = None
    if body is not None:
        data = json.dumps(body, separators=(",", ":")).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(base + path, data=data, headers=headers, method=method)
    try:
        with opener.open(req, timeout=10) as response:
            raw = response.read()
            return response.status, json.loads(raw.decode("utf-8")) if raw else {}
    except urllib.error.HTTPError as error:
        raw = error.read()
        try:
            payload = json.loads(raw.decode("utf-8"))
        except Exception:
            payload = {}
        return error.code, payload

login_status, login = call(
    "POST",
    "/api/v1/auth/login",
    {"email": request["admin_email"], "password": request["admin_password"]},
    authenticated=False,
)
if login_status != 200:
    raise SystemExit(f"administrator login failed: HTTP {login_status}")
action = request["action"]
payload = request.get("payload") or {}
if action == "overview":
    status, overview = call("GET", "/api/v1/admin/overview")
    if status != 200:
        raise SystemExit(f"administrator overview failed: HTTP {status}")
    result = {
        "instances": [
            {
                "id": item.get("id"),
                "status": item.get("status"),
                "name": item.get("name"),
            }
            for item in overview.get("instances") or []
        ],
        "customers": [
            {"id": item.get("id"), "email": item.get("email"), "status": item.get("status")}
            for item in overview.get("customers") or []
        ],
        "gpus": [{"state": item.get("state")} for item in overview.get("gpus") or []],
    }
elif action == "invite":
    status, result = call(
        "POST", "/api/v1/admin/invites", {"email": payload["email"], "ttl_hours": 2}
    )
    if status != 201:
        raise SystemExit(f"invitation creation failed: HTTP {status}")
elif action == "approve_credit":
    status, overview = call("GET", "/api/v1/admin/overview")
    if status != 200:
        raise SystemExit(f"administrator overview failed: HTTP {status}")
    user = next(
        (
            item
            for item in overview.get("customers") or []
            if str(item.get("email") or "").lower() == str(payload["email"]).lower()
        ),
        None,
    )
    if user is None:
        raise SystemExit("registered acceptance account is missing")
    user_id = str(user["id"])
    status, result = call(
        "POST",
        f"/api/v1/admin/accounts/{urllib.parse.quote(user_id)}/status",
        {"status": "APPROVED", "reason": "Phase 3D controlled public SSH acceptance"},
    )
    if status != 200:
        raise SystemExit(f"account approval failed: HTTP {status}")
    status, _ = call(
        "POST",
        f"/api/v1/admin/accounts/{urllib.parse.quote(user_id)}/credit",
        {"amount_usd": 10, "reason": "Phase 3D simulated acceptance credit"},
    )
    if status != 200:
        raise SystemExit(f"simulated credit adjustment failed: HTTP {status}")
    result = {"user_id": user_id}
elif action == "status":
    status, result = call(
        "POST",
        f"/api/v1/admin/accounts/{urllib.parse.quote(str(payload['user_id']))}/status",
        {"status": payload["status"], "reason": payload["reason"]},
    )
    if status != 200:
        raise SystemExit(f"account status update failed: HTTP {status}")
else:
    raise SystemExit("unsupported administrator action")
print(json.dumps(result, sort_keys=True))
'''


class RemoteAdmin:
    def __init__(self, ssh_key: Path, vps_host: str, email: str, password: str) -> None:
        self.ssh_key = ssh_key
        self.vps_host = vps_host
        self.email = email
        self.password = password

    def call(self, action: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        request = {
            "admin_email": self.email,
            "admin_password": self.password,
            "action": action,
            "payload": payload or {},
        }
        completed = run(
            [
                "ssh",
                "-F",
                "/dev/null",
                "-i",
                str(self.ssh_key),
                "-o",
                "IdentitiesOnly=yes",
                "-o",
                "BatchMode=yes",
                "-o",
                "StrictHostKeyChecking=yes",
                "-o",
                f"UserKnownHostsFile={Path.home() / '.ssh' / 'known_hosts'}",
                "-o",
                "GlobalKnownHostsFile=/dev/null",
                f"root@{self.vps_host}",
                "python3 -c " + shlex.quote(REMOTE_ADMIN_SCRIPT),
            ],
            input_text=json.dumps(request),
            timeout=30,
        )
        if completed.returncode != 0:
            raise RuntimeError(
                f"administrator action {action} failed: {completed.stderr[-200:]}"
            )
        value = json.loads(completed.stdout)
        if not isinstance(value, dict):
            raise RuntimeError("administrator action returned invalid data")
        return value


def create_approved_account(
    admin: RemoteAdmin, label: str
) -> tuple[Account, str]:
    email = f"phase3d.{label.lower()}.{secrets.token_hex(4)}@coresome.test"
    password = "Cs-" + secrets.token_urlsafe(18) + "-9aA!"
    invite = admin.call("invite", {"email": email})
    if not invite.get("invite_code"):
        raise RuntimeError("invitation creation returned no code")
    account = Account(email, password, label)
    status, _, _ = account.request(
        "POST",
        "/api/v1/auth/register",
        body={
            "email": email,
            "display_name": f"Phase 3D {label}",
            "password": password,
            "confirm_password": password,
            "invite_code": invite["invite_code"],
        },
        headers={"Origin": BASE},
    )
    if status not in {200, 202}:
        raise RuntimeError(f"invitation registration failed: HTTP {status}")
    approved = admin.call("approve_credit", {"email": email})
    user_id = str(approved["user_id"])
    account.login()
    return account, user_id


def set_account_status(
    admin: RemoteAdmin, user_id: str, status: str, reason: str
) -> None:
    admin.call(
        "status",
        {"user_id": user_id, "status": status, "reason": reason},
    )


def generate_key(directory: Path, label: str) -> tuple[Path, str, str]:
    path = directory / f"{label}_ed25519"
    completed = run(
        [
            "ssh-keygen",
            "-q",
            "-t",
            "ed25519",
            "-N",
            "",
            "-C",
            f"phase3d-{label}",
            "-f",
            str(path),
        ],
        timeout=20,
    )
    if completed.returncode != 0:
        raise RuntimeError("failed to generate acceptance SSH key")
    public = Path(str(path) + ".pub").read_text(encoding="utf-8").strip()
    fingerprint = run(
        ["ssh-keygen", "-lf", str(path), "-E", "sha256"],
        timeout=10,
    ).stdout.split()[1]
    return path, public, fingerprint


def register_key(
    account: Account, name: str, public_key: str
) -> dict[str, Any]:
    status, payload = account.dashboard_write(
        "POST",
        "/api/v1/account/ssh-keys",
        {"name": name, "public_key": public_key},
    )
    if status != 201:
        raise RuntimeError(f"SSH key registration failed: HTTP {status}")
    return payload


def revoke_key(account: Account, key_id: str) -> dict[str, Any]:
    status, payload = account.dashboard_write(
        "DELETE",
        f"/api/v1/account/ssh-keys/{urllib.parse.quote(key_id)}",
    )
    if status != 200 or not payload.get("revoked"):
        raise RuntimeError(f"SSH key revocation failed: HTTP {status}")
    return payload


def find_key(account: Account, fingerprint: str) -> dict[str, Any] | None:
    status, payload, _ = account.request("GET", "/api/v1/account/ssh-keys")
    if status != 200:
        raise RuntimeError("SSH key list unavailable")
    return next(
        (
            item
            for item in payload.get("ssh_keys") or []
            if item.get("fingerprint") == fingerprint
        ),
        None,
    )


def scan_host_key(known_hosts: Path) -> str:
    completed = run(
        ["ssh-keyscan", "-T", "5", "-p", str(PUBLIC_PORT), PUBLIC_HOST],
        timeout=15,
    )
    if completed.returncode != 0 or "ssh-ed25519" not in completed.stdout:
        raise RuntimeError("could not scan the public SSH host key")
    known_hosts.write_text(completed.stdout, encoding="utf-8")
    os.chmod(known_hosts, 0o600)
    fingerprint = run(
        ["ssh-keygen", "-lf", str(known_hosts), "-E", "sha256"],
        timeout=10,
    )
    if fingerprint.returncode != 0:
        raise RuntimeError("could not fingerprint the public SSH host key")
    return fingerprint.stdout.split()[1]


def public_offer(account: Account, gpu_count: int = 1) -> dict[str, Any]:
    status, payload, _ = account.request("GET", "/api/v1/public/offers")
    if status != 200:
        raise RuntimeError("public offers unavailable")
    offer = next(
        (
            item
            for item in payload.get("offers") or []
            if item.get("model") == RTX_4090
            and item.get("location") == "Bistrița, Romania"
            and int(item.get("available_count") or 0) >= gpu_count
        ),
        None,
    )
    if offer is None:
        raise RuntimeError("no available RTX 4090 offer for acceptance")
    return offer


def deploy_instance(
    account: Account,
    name: str,
    offer_id: str,
    *,
    gpu_count: int = 1,
    storage_gb: int | None = None,
    template_id: str = "pytorch-cuda",
) -> tuple[str, dict[str, Any]]:
    storage = storage_gb if storage_gb is not None else max(20, 20 * gpu_count)
    priced = quote(account, offer_id, template_id, gpu_count, storage)
    status, payload = account.dashboard_write(
        "POST",
        "/api/v1/instances",
        {
            "name": name,
            "offer_id": offer_id,
            "template_id": template_id,
            "gpu_count": gpu_count,
            "storage_gb": storage,
            "ssh_key_id": "",
            "expected_pricing_version": priced["pricing_version"],
            "expected_policy_version": priced["policy_version"],
            "expected_hourly_usd": priced["totals"]["per_hour_usd"],
            "env": {},
        },
        idempotency_key="phase3d-public-ssh-" + secrets.token_hex(12),
    )
    if status not in {200, 202}:
        raise RuntimeError(f"deployment rejected: HTTP {status} {payload.get('error')}")
    return str(payload["id"]), priced


def vps_db_counts(
    ssh_key: Path, vps_host: str, deployment_ids: list[str]
) -> dict[str, int]:
    script = r'''
import json, sqlite3, sys
ids = sys.argv[1:]
placeholders = ','.join('?' for _ in ids)
db = sqlite3.connect('file:/var/lib/coresome-gateway/gateway.db?mode=ro', uri=True)
leases = db.execute(
    f"select count(*) from public_ssh_leases where deployment_id in ({placeholders}) and revoked_at is null and closed_at is null",
    ids,
).fetchone()[0]
grants = db.execute(
    f"select count(*) from public_ssh_grants where deployment_id in ({placeholders}) and revoked_at is null",
    ids,
).fetchone()[0]
print(json.dumps({"active_leases": leases, "active_grants": grants}))
'''
    command = (
        "python3 - "
        + " ".join(shlex.quote(item) for item in deployment_ids)
        + " <<'PY'\n"
        + script
        + "\nPY"
    )
    completed = run(
        [
            "ssh",
            "-F",
            "/dev/null",
            "-i",
            str(ssh_key),
            "-o",
            "IdentitiesOnly=yes",
            "-o",
            "BatchMode=yes",
            "-o",
            "StrictHostKeyChecking=yes",
            "-o",
            f"UserKnownHostsFile={Path.home() / '.ssh' / 'known_hosts'}",
            f"root@{vps_host}",
            command,
        ],
        timeout=30,
    )
    if completed.returncode != 0:
        raise RuntimeError("VPS gateway lease verification failed")
    return json.loads(completed.stdout)


def vps_restart_gateway(ssh_key: Path, vps_host: str) -> None:
    completed = run(
        [
            "ssh",
            "-F",
            "/dev/null",
            "-i",
            str(ssh_key),
            "-o",
            "IdentitiesOnly=yes",
            "-o",
            "BatchMode=yes",
            "-o",
            "StrictHostKeyChecking=yes",
            "-o",
            f"UserKnownHostsFile={Path.home() / '.ssh' / 'known_hosts'}",
            f"root@{vps_host}",
            "systemctl restart coresome-gateway.service && "
            "for i in $(seq 1 30); do "
            "curl -fsS http://127.0.0.11:29483/healthz >/dev/null 2>&1 && exit 0; "
            "sleep 0.5; done; exit 1",
        ],
        timeout=40,
    )
    if completed.returncode != 0:
        raise RuntimeError("gateway restart recovery failed")


def wait_mining_restored(account: Account, timeout: float = 180) -> int:
    deadline = time.monotonic() + timeout
    last: dict[str, Any] = {}
    while time.monotonic() < deadline:
        status, payload, _ = account.request("GET", "/api/v1/public/status")
        if status == 200:
            last = payload.get("fleet") or {}
            if (
                int(last.get("currently_available_gpus") or 0) == 20
                and int(last.get("reserved_or_rented_gpus") or 0) == 0
            ):
                return 20
        time.sleep(3)
    raise RuntimeError(f"fleet did not restore 20 available GPUs; last={last}")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--admin-account", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--vps-ssh-key", type=Path, required=True)
    parser.add_argument("--vps-host", default="100.119.169.43")
    parser.add_argument("--restart-gateway", action="store_true")
    args = parser.parse_args()
    if args.admin_account.stat().st_mode & 0o077:
        raise SystemExit("admin account file must be mode 0600")
    admin_raw = json.loads(args.admin_account.read_text(encoding="utf-8"))
    admin = RemoteAdmin(
        args.vps_ssh_key,
        args.vps_host,
        admin_raw["email"],
        admin_raw["password"],
    )
    overview = admin.call("overview")
    active = [
        item
        for item in overview.get("instances") or []
        if item.get("status") in ACTIVE_STATUSES
    ]
    if active:
        raise RuntimeError(
            "acceptance refuses to run while legitimate instances are active"
        )

    evidence: dict[str, Any] = {
        "phase": "3D-public-ssh",
        "started_at": int(time.time()),
        "credentials_recorded": False,
        "private_keys_recorded": False,
        "external_endpoint": f"{PUBLIC_HOST}:{PUBLIC_PORT}",
        "transport": "direct public IPv4; no Tailscale or VPN route",
        "checks": {},
    }
    account_a: Account | None = None
    account_b: Account | None = None
    user_a = ""
    user_b = ""
    deployment_a = ""
    deployment_b = ""
    deployment_ids: list[str] = []
    try:
        account_a, user_a = create_approved_account(admin, "A")
        account_b, user_b = create_approved_account(admin, "B")
        evidence["checks"]["approved_invitation_accounts_created"] = 2

        with tempfile.TemporaryDirectory(prefix="coresome-phase3d-ssh-") as temp_text:
            temp = Path(temp_text)
            os.chmod(temp, 0o700)
            key_a_path, key_a_public, key_a_fp = generate_key(temp, "account_a")
            key_b_path, key_b_public, key_b_fp = generate_key(temp, "account_b")
            key_a = register_key(account_a, "Phase 3D laptop A", key_a_public)
            key_b = register_key(account_b, "Phase 3D laptop B", key_b_public)
            evidence["checks"]["registered_key_fingerprints"] = [
                key_a_fp,
                key_b_fp,
            ]

            known_hosts = temp / "known_hosts"
            scanned_fingerprint = scan_host_key(known_hosts)
            evidence["checks"]["scanned_host_key_fingerprint"] = (
                scanned_fingerprint
            )

            route = run(
                ["ip", "-4", "route", "get", PUBLIC_HOST], timeout=10
            ).stdout.strip()
            if "tailscale" in route.lower() or "tun" in route.lower():
                raise RuntimeError(
                    "public endpoint was reached through a tunnel interface"
                )
            evidence["checks"]["direct_internet_route"] = route

            offer = public_offer(account_a, 1)
            deploy_started = time.monotonic()
            deployment_a, priced_a = deploy_instance(
                account_a, "phase3d-public-ssh-a", offer["id"]
            )
            deployment_ids.append(deployment_a)
            ready_a = wait_for_status(account_a, deployment_a, {"READY"})
            ready_seconds = round(time.monotonic() - deploy_started, 3)
            ssh_a = ready_a.get("ssh") or {}
            if (
                ssh_a.get("mode") != "public"
                or ssh_a.get("host") != PUBLIC_HOST
                or int(ssh_a.get("port") or 0) != PUBLIC_PORT
                or not ssh_a.get("publicly_exposed")
            ):
                raise RuntimeError("instance did not expose authoritative public SSH")
            if ssh_a.get("host_key_fingerprint") != scanned_fingerprint:
                raise RuntimeError("dashboard host-key fingerprint did not match ingress")
            if str(ssh_a.get("command") or "").startswith("ssh -p 2222 "):
                pass
            else:
                raise RuntimeError("authoritative SSH command did not use public port")
            route_a = str(ssh_a["route"])
            evidence["checks"]["deployment_ready_seconds"] = ready_seconds
            evidence["checks"]["hourly_rate_usd"] = priced_a["totals"]["per_hour_usd"]
            evidence["checks"]["host_key_verification"] = "matched"

            gpu_output = assert_ssh_ok(
                key_a_path,
                known_hosts,
                route_a,
                "nvidia-smi --query-gpu=name,memory.total --format=csv,noheader",
            ).strip()
            if "RTX 4090" not in gpu_output:
                raise RuntimeError("public SSH workload did not expose an RTX 4090")
            probe = (
                "python3 -c '"
                "import json, os, torch; "
                "assert torch.cuda.device_count() == 1; "
                "x = torch.arange(1048576, device=\"cuda\", dtype=torch.float32); "
                "value = (x * x).sum().item(); "
                "assert value > 0; "
                "print(json.dumps({\"devices\":torch.cuda.device_count(),"
                "\"gpu\":torch.cuda.get_device_name(0),"
                "\"torch\":torch.__version__,\"cuda\":torch.version.cuda,"
                "\"sum\":value,\"vscode\":os.environ.get(\"VSCODE_AGENT_FOLDER\")}))'"
            )
            probe_result = json.loads(
                assert_ssh_ok(
                    key_a_path, known_hosts, route_a, probe, timeout=90
                ).strip()
            )
            if probe_result["devices"] != 1 or probe_result["gpu"] != "NVIDIA GeForce RTX 4090":
                raise RuntimeError("PyTorch did not see exactly one allocated GPU")
            if probe_result["vscode"] != "/workspace/.vscode-server":
                raise RuntimeError("VS Code remote server directory is not workspace-backed")
            evidence["checks"]["pytorch_cuda"] = probe_result

            interactive = subprocess.Popen(
                ssh_argv(
                    key_a_path,
                    known_hosts,
                    route_a,
                    "",
                    pty=True,
                )[:-1],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )
            try:
                shell_output, shell_error = interactive.communicate(
                    "printf 'PUBLIC_SSH_PTY_OK\\n'\nexit\n", timeout=30
                )
            except subprocess.TimeoutExpired:
                interactive.kill()
                raise RuntimeError("interactive PTY shell timed out")
            if interactive.returncode != 0 or "PUBLIC_SSH_PTY_OK" not in shell_output:
                raise RuntimeError(
                    f"interactive PTY shell failed: rc={interactive.returncode} {shell_error[-200:]}"
                )
            evidence["checks"]["interactive_pty"] = True

            root_ro = ssh_run(
                key_a_path,
                known_hosts,
                route_a,
                "touch /root/phase3d-readonly-test",
            )
            if root_ro.returncode == 0:
                raise RuntimeError("container /root unexpectedly accepted writes")
            evidence["checks"]["readonly_root_preserved"] = True

            quota_result = json.loads(
                assert_ssh_ok(
                    key_a_path,
                    known_hosts,
                    route_a,
                    "python3 -c 'import json,shutil; s=shutil.disk_usage(\"/workspace\"); print(json.dumps({\"total\":s.total,\"free\":s.free}))'",
                )
            )
            if not (19 * 1024**3 <= int(quota_result["total"]) <= 21 * 1024**3):
                raise RuntimeError("workspace capacity did not match the 20 GiB allocation")
            evidence["checks"]["workspace_capacity_bytes"] = quota_result["total"]

            local_dir = temp / "local"
            local_dir.mkdir()
            upload_path = local_dir / "phase3d-large.bin"
            original_sha = write_pattern_file(upload_path, 64, b"phase3d-public-ssh")
            scp_options = [
                "scp",
                "-F",
                "/dev/null",
                "-P",
                str(PUBLIC_PORT),
                *ssh_common_options(key_a_path, known_hosts),
            ]
            completed = run(
                [
                    *scp_options,
                    str(upload_path),
                    f"{route_a}@{PUBLIC_HOST}:/workspace/phase3d-large.bin",
                ],
                timeout=120,
            )
            if completed.returncode != 0:
                raise RuntimeError("SCP upload failed")
            remote_sha = assert_ssh_ok(
                key_a_path,
                known_hosts,
                route_a,
                "sha256sum /workspace/phase3d-large.bin",
            ).split()[0]
            if remote_sha != original_sha:
                raise RuntimeError("SCP upload checksum mismatch")
            downloaded = temp / "downloaded-large.bin"
            completed = run(
                [
                    *scp_options,
                    f"{route_a}@{PUBLIC_HOST}:/workspace/phase3d-large.bin",
                    str(downloaded),
                ],
                timeout=120,
            )
            if completed.returncode != 0 or sha256_file(downloaded) != original_sha:
                raise RuntimeError("SCP download checksum mismatch")

            legacy_download = temp / "legacy-scp.bin"
            completed = run(
                [
                    *scp_options,
                    "-O",
                    f"{route_a}@{PUBLIC_HOST}:/workspace/phase3d-large.bin",
                    str(legacy_download),
                ],
                timeout=120,
            )
            if completed.returncode != 0 or sha256_file(legacy_download) != original_sha:
                raise RuntimeError("legacy SCP download checksum mismatch")
            evidence["checks"]["scp_sha256"] = original_sha

            directory_source = temp / "directory-transfer"
            (directory_source / "nested").mkdir(parents=True)
            (directory_source / "alpha.txt").write_text("alpha\n", encoding="utf-8")
            (directory_source / "nested" / "beta.txt").write_text("beta\n", encoding="utf-8")
            completed = run(
                [
                    *scp_options,
                    "-O",
                    "-r",
                    str(directory_source),
                    f"{route_a}@{PUBLIC_HOST}:/workspace/",
                ],
                timeout=60,
            )
            if completed.returncode != 0:
                raise RuntimeError("recursive SCP upload failed")
            directory_download = temp / "directory-download"
            completed = run(
                [
                    *scp_options,
                    "-O",
                    "-r",
                    f"{route_a}@{PUBLIC_HOST}:/workspace/directory-transfer",
                    str(directory_download),
                ],
                timeout=60,
            )
            if (
                completed.returncode != 0
                or (directory_download / "nested" / "beta.txt").read_text(encoding="utf-8")
                != "beta\n"
            ):
                raise RuntimeError("recursive SCP download failed")

            sftp_source = temp / "sftp-source.bin"
            sftp_sha = write_pattern_file(sftp_source, 8, b"phase3d-sftp")
            sftp_batch = temp / "sftp.batch"
            sftp_target = temp / "sftp-download.bin"
            sftp_batch.write_text(
                f"put {sftp_source} /workspace/sftp-roundtrip.bin\n"
                f"get /workspace/sftp-roundtrip.bin {sftp_target}\n"
                "ls -l /workspace\nbye\n",
                encoding="utf-8",
            )
            completed = run(
                [
                    "sftp",
                    "-F",
                    "/dev/null",
                    "-P",
                    str(PUBLIC_PORT),
                    *ssh_common_options(key_a_path, known_hosts),
                    "-b",
                    str(sftp_batch),
                    f"{route_a}@{PUBLIC_HOST}",
                ],
                timeout=90,
            )
            if completed.returncode != 0 or sha256_file(sftp_target) != sftp_sha:
                raise RuntimeError("SFTP round trip failed")
            evidence["checks"]["sftp_sha256"] = sftp_sha
            evidence["checks"]["directory_transfer"] = True

            remote_forward = ssh_run(
                key_a_path,
                known_hosts,
                route_a,
                "true",
                extra=[
                    "-N",
                    "-o",
                    "ExitOnForwardFailure=yes",
                    "-R",
                    "0:127.0.0.1:22",
                ],
                timeout=12,
            )
            if remote_forward.returncode == 0:
                raise RuntimeError("reverse port forwarding was accepted")
            agent_output = assert_ssh_ok(
                key_a_path,
                known_hosts,
                route_a,
                "python3 -c 'import os; print(os.environ.get(\"SSH_AUTH_SOCK\",\"\"))'",
                extra=["-A"],
            ).strip()
            if agent_output:
                raise RuntimeError("SSH agent forwarding was accepted")
            evidence["checks"]["reverse_forwarding_denied"] = True
            evidence["checks"]["agent_forwarding_denied"] = True

            # VS Code Remote SSH transport contract: the generated config,
            # strict host checking, workspace-backed server folder, file edit,
            # remote command, CUDA, and reconnect are all exercised here.
            config_text = str(ssh_a.get("vs_code_config") or "")
            config_text = config_text.replace(
                "IdentityFile ~/.ssh/coresome_customer",
                f"IdentityFile {key_a_path}",
            )
            config_text += (
                f"\n  UserKnownHostsFile {known_hosts}"
                "\n  GlobalKnownHostsFile /dev/null"
                "\n  ForwardAgent no"
                "\n  ProxyJump none\n"
            )
            vscode_config = temp / "ssh_config"
            vscode_config.write_text(config_text, encoding="utf-8")
            os.chmod(vscode_config, 0o600)
            alias = config_text.splitlines()[0].split(" ", 1)[1]
            expanded = run(["ssh", "-F", str(vscode_config), "-G", alias])
            values = {}
            for line in expanded.stdout.splitlines():
                parts = line.split(None, 1)
                if len(parts) == 2:
                    values.setdefault(parts[0], parts[1])
            if (
                values.get("hostname") != PUBLIC_HOST
                or values.get("port") != str(PUBLIC_PORT)
                or values.get("user") != route_a
                or values.get("stricthostkeychecking") not in {"yes", "true"}
                or values.get("forwardagent") != "no"
                or values.get("proxyjump", "none") not in {"none", ""}
                or values.get("proxycommand", "") not in {"", "none"}
            ):
                raise RuntimeError("VS Code SSH config did not preserve the public route")
            vscode_command = (
                "python3 -c '"
                "from pathlib import Path; "
                "p=Path(\"/workspace/.vscode-server/bin/phase3d/server.json\"); "
                "p.parent.mkdir(parents=True,exist_ok=True); "
                "p.write_text(\"{\\\"ready\\\":true}\"); "
                "print(p.read_text())'"
            )
            first = run(
                [
                    "ssh",
                    "-F",
                    str(vscode_config),
                    "-o",
                    "BatchMode=yes",
                    alias,
                    vscode_command,
                ]
            )
            if first.returncode != 0:
                raise RuntimeError("VS Code transport edit command failed")
            first_edit = first.stdout.strip()
            second = run(
                [
                    "ssh",
                    "-F",
                    str(vscode_config),
                    "-o",
                    "BatchMode=yes",
                    alias,
                    "cat /workspace/.vscode-server/bin/phase3d/server.json",
                ]
            )
            if second.returncode != 0:
                raise RuntimeError("VS Code transport reconnect failed")
            second_read = second.stdout.strip()
            if first_edit != '{"ready":true}' or second_read != first_edit:
                raise RuntimeError("VS Code workspace edit did not persist across reconnect")
            evidence["checks"]["vscode_remote_transport"] = {
                "ssh_config_expanded": True,
                "strict_host_key": True,
                "agent_forwarding_disabled": True,
                "workspace_server_folder": "/workspace/.vscode-server",
                "edit_persisted_across_reconnect": True,
                "remote_python_and_cuda": True,
                "full_gui_automation": False,
                "limitation": (
                    "Headless acceptance validated the complete SSH transport "
                    "and workspace-backed Remote-SSH bootstrap contract; it "
                    "did not automate the desktop Electron UI."
                ),
            }

            # Browser logout must not unintentionally close a public SSH key
            # session; key revocation has the separate, explicit lifecycle.
            long_session = subprocess.Popen(
                ssh_argv(key_a_path, known_hosts, route_a, "sleep 120"),
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                text=True,
            )
            time.sleep(2)
            if long_session.poll() is not None:
                raise RuntimeError("long-lived SSH session failed before logout test")
            status, _ = account_a.dashboard_write(
                "POST", "/api/v1/auth/logout", {}
            )
            if status != 200:
                raise RuntimeError("browser logout failed")
            time.sleep(3)
            if long_session.poll() is not None:
                raise RuntimeError("browser logout incorrectly closed public SSH")
            account_a.login()
            already_closed, _ = wait_process_exit(long_session, 1)
            if already_closed:
                raise RuntimeError("browser logout incorrectly closed public SSH")
            evidence["checks"]["browser_logout_leaves_ssh_independent"] = True

            # Revocation closes an active public SSH session and rejects new
            # authentication; restoring the key restores access immediately.
            current_a = find_key(account_a, key_a_fp)
            if current_a is None:
                raise RuntimeError("registered account A key disappeared")
            revoke_key(account_a, str(current_a["id"]))
            revoked_closed, _ = wait_process_exit(long_session, 12)
            if not revoked_closed:
                raise RuntimeError("key revocation did not close the active SSH session")
            rejected = ssh_run(
                key_a_path, known_hosts, route_a, "true", timeout=15
            )
            if rejected.returncode == 0:
                raise RuntimeError("revoked SSH key was still accepted")
            csrf_files = account_a.open_files_session(deployment_a)
            status, _, retained = account_a.files_request(
                deployment_a,
                csrf_files,
                "GET",
                "download?path=%2Fphase3d-large.bin",
            )
            if status != 200 or hashlib.sha256(retained).hexdigest() != original_sha:
                raise RuntimeError("browser File Manager stopped working after key revocation")
            restored_key = register_key(account_a, "Phase 3D laptop A restored", key_a_public)
            key_a = restored_key
            restored = False
            for _ in range(10):
                if ssh_run(key_a_path, known_hosts, route_a, "true").returncode == 0:
                    restored = True
                    break
                time.sleep(1)
            if not restored:
                raise RuntimeError("restored SSH key was not accepted")
            evidence["checks"]["key_revocation_and_restore"] = True

            # Account B and independent isolation while A remains running.
            deployment_b, _ = deploy_instance(
                account_b, "phase3d-public-ssh-b", offer["id"]
            )
            deployment_ids.append(deployment_b)
            ready_b = wait_for_status(account_b, deployment_b, {"READY"})
            ssh_b = ready_b.get("ssh") or {}
            route_b = str(ssh_b.get("route") or "")
            if not route_b or route_b == route_a:
                raise RuntimeError("deployment routes were not deployment-scoped")
            if ssh_run(key_b_path, known_hosts, route_a, "true").returncode == 0:
                raise RuntimeError("account B key reached account A route")
            if ssh_run(key_a_path, known_hosts, route_b, "true").returncode == 0:
                raise RuntimeError("account A key reached account B route")
            if ssh_run(key_b_path, known_hosts, route_b, "true").returncode != 0:
                raise RuntimeError("legitimate account B access was disrupted by wrong-key attempts")
            if ssh_run(key_a_path, known_hosts, route_a, "true").returncode != 0:
                raise RuntimeError("legitimate account A access was disrupted by wrong-key attempts")
            assert_ssh_ok(
                key_b_path,
                known_hosts,
                route_b,
                "printf b-only > /workspace/account-b-marker.txt",
            )
            if ssh_run(
                key_a_path,
                known_hosts,
                route_a,
                "test -e /workspace/account-b-marker.txt",
            ).returncode == 0:
                raise RuntimeError("customer workspaces were visible across accounts")
            cross_status, _, _ = account_b.request(
                "GET",
                f"/api/v1/instances/{urllib.parse.quote(deployment_a)}",
                allow_error=True,
            )
            if cross_status != 404:
                raise RuntimeError("cross-account instance detail was not hidden")
            evidence["checks"]["two_account_isolation"] = True

            # Stop closes public SSH, preserves storage-only browser access,
            # and Start recreates access with the same stable route.
            long_a = subprocess.Popen(
                ssh_argv(key_a_path, known_hosts, route_a, "sleep 120"),
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                text=True,
            )
            time.sleep(2)
            status, _ = account_a.dashboard_write(
                "POST",
                f"/api/v1/instances/{urllib.parse.quote(deployment_a)}/stop",
                {},
            )
            if status not in {200, 202}:
                raise RuntimeError("Stop request failed")
            stopped_a = wait_for_status(account_a, deployment_a, {"STOPPED"})
            if not stopped_a["storage"]["gpu_released"]:
                raise RuntimeError("Stop did not release compute")
            stop_closed, _ = wait_process_exit(long_a, 25)
            if not stop_closed:
                raise RuntimeError("Stop did not close the active public SSH session")
            if ssh_run(key_a_path, known_hosts, route_a, "true").returncode == 0:
                raise RuntimeError("public SSH remained available while stopped")
            csrf_stopped = account_a.open_files_session(deployment_a)
            stopped_file = b"phase3d stopped upload\n" + secrets.token_bytes(32768)
            account_a.upload_file(
                deployment_a,
                csrf_stopped,
                "/phase3d-stopped.bin",
                stopped_file,
            )
            status, _, stopped_read = account_a.files_request(
                deployment_a,
                csrf_stopped,
                "GET",
                "download?path=%2Fphase3d-stopped.bin",
            )
            if status != 200 or stopped_read != stopped_file:
                raise RuntimeError("File Manager failed while compute was stopped")
            evidence["checks"]["stop_revokes_ssh_and_preserves_files"] = True

            status, _ = account_a.dashboard_write(
                "POST",
                f"/api/v1/instances/{urllib.parse.quote(deployment_a)}/start",
                {},
            )
            if status not in {200, 202}:
                raise RuntimeError("Start request failed")
            started_a = wait_for_status(account_a, deployment_a, {"READY"}, timeout=300)
            if started_a["ssh"]["route"] != route_a:
                raise RuntimeError("route changed across Stop/Start")
            if ssh_run(key_a_path, known_hosts, route_a, "true").returncode != 0:
                raise RuntimeError("public SSH did not recover after Start")
            persisted = assert_ssh_ok(
                key_a_path,
                known_hosts,
                route_a,
                "sha256sum /workspace/phase3d-large.bin",
            ).split()[0]
            if persisted != original_sha:
                raise RuntimeError("workspace checksum changed across Stop/Start")
            evidence["checks"]["start_restores_ssh_and_workspace"] = True

            # Restart is its own lifecycle action: revoke, transition, and
            # restore the stable public route and encrypted workspace.
            long_restart = subprocess.Popen(
                ssh_argv(key_a_path, known_hosts, route_a, "sleep 120"),
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                text=True,
            )
            time.sleep(2)
            status, _ = account_a.dashboard_write(
                "POST",
                f"/api/v1/instances/{urllib.parse.quote(deployment_a)}/restart",
                {},
            )
            if status not in {200, 202}:
                raise RuntimeError("Restart request failed")
            restart_closed, _ = wait_process_exit(long_restart, 25)
            if not restart_closed:
                raise RuntimeError("Restart did not close the active SSH session")
            restarted_a = wait_for_restart(account_a, deployment_a)
            if restarted_a["ssh"]["route"] != route_a:
                raise RuntimeError("route changed across Restart")
            if ssh_run(key_a_path, known_hosts, route_a, "true").returncode != 0:
                raise RuntimeError("public SSH did not recover after Restart")
            evidence["checks"]["restart_revokes_and_restores_ssh"] = True

            # Controlled gateway recovery. Only temporary acceptance workloads
            # exist; browser, Docker, Tailscale, and zle-prod are untouched.
            if args.restart_gateway:
                long_gateway = subprocess.Popen(
                    ssh_argv(key_b_path, known_hosts, route_b, "sleep 120"),
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    text=True,
                )
                time.sleep(2)
                vps_restart_gateway(args.vps_ssh_key, args.vps_host)
                gateway_closed, _ = wait_process_exit(long_gateway, 20)
                if not gateway_closed:
                    raise RuntimeError("gateway restart did not close active SSH")
                recovered = False
                for _ in range(15):
                    if ssh_run(key_b_path, known_hosts, route_b, "true").returncode == 0:
                        recovered = True
                        break
                    time.sleep(1)
                if not recovered:
                    raise RuntimeError("public SSH did not recover after gateway restart")
                evidence["checks"]["gateway_restart_recovery"] = True

            # Account suspension revokes active sessions; restoring approval
            # re-enables the existing registered key without recreating.
            long_b = subprocess.Popen(
                ssh_argv(key_b_path, known_hosts, route_b, "sleep 120"),
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                text=True,
            )
            time.sleep(2)
            set_account_status(
                admin,
                user_b,
                "SUSPENDED",
                "Phase 3D controlled suspension acceptance",
            )
            suspension_closed, _ = wait_process_exit(long_b, 15)
            if not suspension_closed:
                raise RuntimeError("account suspension did not close public SSH")
            if ssh_run(key_b_path, known_hosts, route_b, "true").returncode == 0:
                raise RuntimeError("suspended account still passed public SSH")
            set_account_status(
                admin,
                user_b,
                "APPROVED",
                "Phase 3D acceptance restoration",
            )
            account_b.login()
            recovered = False
            for _ in range(15):
                if ssh_run(key_b_path, known_hosts, route_b, "true").returncode == 0:
                    recovered = True
                    break
                time.sleep(1)
            if not recovered:
                raise RuntimeError("restored account did not regain public SSH")
            evidence["checks"]["account_suspension_and_restore"] = True

            # Terminate A while B is active. B must remain uninterrupted and
            # A's stale route must be denied even with B's valid key.
            long_a_terminate = subprocess.Popen(
                ssh_argv(key_a_path, known_hosts, route_a, "sleep 120"),
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                text=True,
            )
            time.sleep(2)
            terminated_a = terminate(account_a, deployment_a)
            deployment_a = ""
            terminate_closed, _ = wait_process_exit(long_a_terminate, 25)
            if not terminate_closed:
                raise RuntimeError("Terminate did not close the active SSH session")
            if ssh_run(key_a_path, known_hosts, route_a, "true").returncode == 0:
                raise RuntimeError("terminated route still accepted its former key")
            if ssh_run(key_b_path, known_hosts, route_a, "true").returncode == 0:
                raise RuntimeError("stale terminated route accepted another account key")
            if ssh_run(key_b_path, known_hosts, route_b, "true").returncode != 0:
                raise RuntimeError("terminating account A disrupted account B")
            status, _, _ = account_a.request(
                "GET",
                f"/api/v1/instances/{urllib.parse.quote(deployment_b)}",
                allow_error=True,
            )
            if status != 404:
                raise RuntimeError("terminated account retained cross-account visibility")
            evidence["checks"]["terminate_revokes_route_and_preserves_other_account"] = True

            terminated_b = terminate(account_b, deployment_b)
            deployment_b = ""
            if ssh_run(key_b_path, known_hosts, route_b, "true").returncode == 0:
                raise RuntimeError("terminated account B route remained reachable")

            counts = vps_db_counts(
                args.vps_ssh_key, args.vps_host, deployment_ids
            )
            evidence["checks"]["gateway_active_records_after_termination"] = counts
            if counts["active_leases"] or counts["active_grants"]:
                raise RuntimeError("termination left active gateway SSH records")

            restored_gpus = wait_mining_restored(account_a)
            evidence["checks"]["mining_restored_gpus"] = restored_gpus
            evidence["checks"]["final_instance_statuses"] = {
                "a": terminated_a["status"],
                "b": terminated_b["status"],
            }
            evidence["passed"] = True
    finally:
        cleanup: dict[str, str] = {}
        for label, account, deployment_id in (
            ("a", account_a, deployment_a),
            ("b", account_b, deployment_b),
        ):
            if account is not None and deployment_id:
                try:
                    cleanup[label] = terminate(account, deployment_id)["status"]
                except Exception as error:
                    cleanup[label] = f"cleanup_error:{type(error).__name__}"
        if account_a is not None:
            try:
                keys = account_a.request("GET", "/api/v1/account/ssh-keys")[1]
                for item in keys.get("ssh_keys") or []:
                    if str(item.get("name") or "").startswith("Phase 3D"):
                        revoke_key(account_a, str(item["id"]))
            except Exception:
                pass
        if account_b is not None:
            try:
                keys = account_b.request("GET", "/api/v1/account/ssh-keys")[1]
                for item in keys.get("ssh_keys") or []:
                    if str(item.get("name") or "").startswith("Phase 3D"):
                        revoke_key(account_b, str(item["id"]))
            except Exception:
                pass
        for user_id in (user_a, user_b):
            if user_id:
                try:
                    set_account_status(
                        admin,
                        user_id,
                        "SUSPENDED",
                        "Phase 3D acceptance complete",
                    )
                except Exception:
                    pass
        evidence["cleanup"] = cleanup
        evidence["finished_at"] = int(time.time())
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(
            json.dumps(evidence, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
    print(
        json.dumps(
            {"passed": evidence.get("passed"), "output": str(args.output)},
            sort_keys=True,
        )
    )
    return 0 if evidence.get("passed") else 1


if __name__ == "__main__":
    raise SystemExit(main())
