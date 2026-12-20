from __future__ import annotations

import argparse
import json
import os
import ssl
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path
from typing import Any

from .common import load_json
from .core import Orchestrator
from .database import Database
from .state_machine import add_event


def load_control_config(path: str) -> dict[str, Any]:
    config = load_json(Path(path))
    if not isinstance(config, dict):
        raise RuntimeError(f"invalid config: {path}")
    return config


def admin_request(
    config: dict[str, Any],
    method: str,
    path: str,
    body: dict[str, Any] | None = None,
    headers: dict[str, str] | None = None,
    timeout: float = 30,
) -> dict[str, Any]:
    token = Path(config["admin_token_file"]).read_text(encoding="utf-8").strip()
    bind = config["admin_bind"]
    host = "127.0.0.1" if bind in {"0.0.0.0", "::"} else bind
    url = f"https://{host}:{int(config['admin_port'])}{path}"
    request_headers = {
        "Authorization": f"Bearer {token}",
        **(headers or {}),
    }
    data = None
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        request_headers["Content-Type"] = "application/json"
    request = urllib.request.Request(
        url, data=data, headers=request_headers, method=method
    )
    context = ssl.create_default_context(cafile=config["pki"]["ca_cert"])
    try:
        with urllib.request.urlopen(
            request, context=context, timeout=timeout
        ) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as error:
        raw = error.read().decode("utf-8", errors="replace")
        try:
            payload = json.loads(raw)
        except json.JSONDecodeError:
            payload = {"error": raw}
        raise RuntimeError(
            f"HTTP {error.code}: {payload.get('error', raw)}"
        ) from error


def wait_for_instance(
    config: dict[str, Any],
    instance_id: str,
    targets: set[str],
    timeout: float,
) -> dict[str, Any]:
    deadline = time.monotonic() + timeout
    while True:
        data = admin_request(
            config, "GET", f"/api/v1/instances/{urllib.parse.quote(instance_id)}"
        )
        if data["status"] in targets or data["status"] in {
            "FAILED",
            "TERMINATED",
            "INTERRUPTED",
        }:
            return data
        if time.monotonic() >= deadline:
            raise TimeoutError(
                f"instance {instance_id} remained {data['status']} after {timeout}s"
            )
        time.sleep(1)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="coresome-ctl")
    parser.add_argument(
        "--config",
        default=os.environ.get(
            "CORESOME_CONTROL_CONFIG", "/etc/coresome-control-plane/config.json"
        ),
    )
    sub = parser.add_subparsers(dest="command", required=True)

    token = sub.add_parser("enroll-token")
    token.add_argument("--host-id", required=True)
    token.add_argument("--name", required=True)
    token.add_argument("--location", default="internal")
    token.add_argument("--ttl", type=int, default=3600)
    token.add_argument("--output", required=True)

    quarantine = sub.add_parser("quarantine")
    quarantine.add_argument("--gpu-uuid", required=True)
    quarantine.add_argument("--reason", required=True)
    quarantine.add_argument("--clear", action="store_true")

    sanitization = sub.add_parser(
        "record-gpu-sanitization",
        help="record append-only measured sanitization evidence for one exact GPU UUID",
    )
    sanitization.add_argument("--gpu-uuid", required=True)
    sanitization.add_argument("--evidence-file", required=True)
    sanitization.add_argument("--actor", default=os.environ.get("SUDO_USER", "operator"))
    sanitization.add_argument("--approved-by", required=True)

    revoke = sub.add_parser("revoke-host-certificate")
    revoke.add_argument("--host-id", required=True)

    sub.add_parser("overview")
    sub.add_parser("instances")
    sub.add_parser("hosts")
    sub.add_parser("gpus")
    sub.add_parser("usage")
    sub.add_parser("events")
    sub.add_parser("gpu-events")

    create = sub.add_parser("create")
    create.add_argument("--name", required=True)
    create.add_argument("--image", required=True)
    create.add_argument("--gpu-count", type=int, default=1)
    create.add_argument("--vcpus", type=int)
    create.add_argument("--memory-mb", type=int)
    create.add_argument(
        "--storage-gb",
        "--disk-gb",
        dest="storage_gb",
        type=float,
        help="Local ephemeral storage reservation in GiB",
    )
    create.add_argument("--ssh-key-file", required=True)
    create.add_argument("--preferred-host")
    create.add_argument("--location")
    create.add_argument("--owner", default="internal")
    create.add_argument(
        "--gpu-uuid",
        action="append",
        dest="gpu_uuids",
        help="Exact GPU UUID to allocate; repeat for multiple GPUs",
    )
    create.add_argument("--env", default="{}")
    create.add_argument("--same-model-only", action="store_true")
    create.add_argument("--idempotency-key")
    create.add_argument("--wait", choices=["ready", "terminal"])
    create.add_argument("--timeout", type=float, default=180)

    for action in ("start", "stop", "terminate"):
        cmd = sub.add_parser(action)
        cmd.add_argument("instance_id")
        cmd.add_argument("--wait", action="store_true")
        cmd.add_argument("--timeout", type=float, default=120)

    logs = sub.add_parser("logs")
    logs.add_argument("instance_id")
    logs.add_argument("--tail", type=int, default=200)

    status = sub.add_parser("status")
    status.add_argument("instance_id")
    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    config = load_control_config(args.config)

    if args.command == "enroll-token":
        database = Database(config["database"], config["migrations_dir"])
        database.migrate()
        core = Orchestrator(database, config)
        token, expires = core.create_enrollment_token(
            args.host_id, args.name, args.location, args.ttl
        )
        output = Path(args.output)
        output.write_text(token + "\n", encoding="utf-8")
        os.chmod(output, 0o600)
        print(
            json.dumps(
                {
                    "host_id": args.host_id,
                    "expires_at": expires,
                    "token_file": str(output),
                }
            )
        )
        return 0

    if args.command == "quarantine":
        database = Database(config["database"], config["migrations_dir"])
        connection = database.connect()
        try:
            with database.transaction(connection):
                if args.clear:
                    connection.execute(
                        """
                        UPDATE gpus SET commercial_qualified = 1,
                            qualification_reason = NULL, updated_at = ?
                        WHERE gpu_uuid = ?
                        """,
                        (time.time(), args.gpu_uuid),
                    )
                else:
                    connection.execute(
                        """
                        UPDATE gpus SET commercial_qualified = 0,
                            qualification_reason = ?, updated_at = ?
                        WHERE gpu_uuid = ?
                        """,
                        (args.reason, time.time(), args.gpu_uuid),
                    )
                add_event(
                    connection,
                    "gpu_quarantine_changed",
                    f"Commercial qualification {'cleared' if args.clear else 'revoked'} for {args.gpu_uuid}",
                    severity="warning",
                    gpu_uuid=args.gpu_uuid,
                    detail={"reason": args.reason, "cleared": args.clear},
                )
        finally:
            connection.close()
        print(json.dumps({"gpu_uuid": args.gpu_uuid, "cleared": args.clear}))
        return 0

    if args.command == "record-gpu-sanitization":
        evidence_path = Path(args.evidence_file)
        try:
            mode = evidence_path.stat().st_mode
        except OSError as error:
            raise SystemExit("sanitization evidence file is unavailable") from error
        if mode & 0o007:
            raise SystemExit(
                "sanitization evidence file must not be accessible to other users"
            )
        if evidence_path.stat().st_size > 1_048_576:
            raise SystemExit("sanitization evidence file exceeds 1 MiB")
        payload = json.loads(evidence_path.read_text(encoding="utf-8"))
        database = Database(config["database"], config["migrations_dir"])
        database.migrate()
        core = Orchestrator(database, config)
        try:
            result = core.record_gpu_sanitization(
                args.gpu_uuid,
                payload,
                actor=args.actor,
                approved_by=args.approved_by,
            )
        finally:
            database.close()
        print(json.dumps(result, indent=2, sort_keys=True))
        return 0

    if args.command == "revoke-host-certificate":
        result = admin_request(
            config,
            "POST",
            f"/api/v1/hosts/{urllib.parse.quote(args.host_id)}/revoke-certificate",
            {},
        )
        print(json.dumps(result, indent=2, sort_keys=True))
        return 0

    if args.command in {
        "overview",
        "instances",
        "hosts",
        "gpus",
        "usage",
        "events",
        "gpu-events",
    }:
        mapping = {
            "overview": "/api/v1/overview",
            "instances": "/api/v1/instances",
            "hosts": "/api/v1/hosts",
            "gpus": "/api/v1/gpus",
            "usage": "/api/v1/usage",
            "events": "/api/v1/events",
            "gpu-events": "/api/v1/gpu-events",
        }
        print(
            json.dumps(
                admin_request(config, "GET", mapping[args.command]),
                indent=2,
                sort_keys=True,
            )
        )
        return 0

    if args.command == "create":
        ssh_key = Path(args.ssh_key_file).read_text(encoding="utf-8").strip()
        env = json.loads(args.env)
        body: dict[str, Any] = {
            "name": args.name,
            "image": args.image,
            "gpu_count": args.gpu_count,
            "ssh_public_key": ssh_key,
            "owner": args.owner,
            "env": env,
            "same_model_only": args.same_model_only,
        }
        for key in (
            "vcpus",
            "memory_mb",
            "disk_gb",
            "storage_gb",
            "preferred_host",
            "location",
            "gpu_uuids",
        ):
            value = getattr(args, key, None)
            if value is not None:
                body[key] = value
        headers = {
            "Idempotency-Key": args.idempotency_key or f"cli-{uuid.uuid4()}"
        }
        created = admin_request(
            config, "POST", "/api/v1/instances", body, headers
        )
        if args.wait:
            created = wait_for_instance(
                config,
                created["id"],
                {"READY"} if args.wait == "ready" else {"TERMINATED"},
                args.timeout,
            )
        print(json.dumps(created, indent=2, sort_keys=True))
        return 0

    if args.command in {"start", "stop", "terminate"}:
        result = admin_request(
            config,
            "POST",
            f"/api/v1/instances/{urllib.parse.quote(args.instance_id)}/{args.command}",
            {},
        )
        if args.wait:
            targets = {
                "start": {"READY"},
                "stop": {"STOPPED"},
                "terminate": {"TERMINATED", "FAILED"},
            }[args.command]
            result = wait_for_instance(
                config, args.instance_id, targets, args.timeout
            )
        print(json.dumps(result, indent=2, sort_keys=True))
        return 0

    if args.command == "logs":
        print(
            json.dumps(
                admin_request(
                    config,
                    "GET",
                    f"/api/v1/instances/{urllib.parse.quote(args.instance_id)}/logs?tail={args.tail}",
                    timeout=20,
                ),
                indent=2,
                sort_keys=True,
            )
        )
        return 0

    if args.command == "status":
        print(
            json.dumps(
                admin_request(
                    config,
                    "GET",
                    f"/api/v1/instances/{urllib.parse.quote(args.instance_id)}",
                ),
                indent=2,
                sort_keys=True,
            )
        )
        return 0

    parser.error("unsupported command")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())

