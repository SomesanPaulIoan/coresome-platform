from __future__ import annotations

import json
import secrets
import sqlite3
import time
import uuid
from dataclasses import dataclass
from typing import Any

from .common import (
    INSTANCE_ACTIVE_STATES,
    utc_iso,
    utc_now,
    validate_env,
    validate_image,
    validate_ssh_public_key,
)
from .database import Database
from .state_machine import add_event, transition_gpu


class SchedulingError(RuntimeError):
    pass


class NoCapacityError(SchedulingError):
    pass


class ConflictError(SchedulingError):
    pass


@dataclass(frozen=True)
class Placement:
    host_id: str
    gpu_uuids: tuple[str, ...]
    model: str | None
    mixed_models: bool


class Scheduler:
    def __init__(self, database: Database, config: dict[str, Any]) -> None:
        self.database = database
        self.config = config

    def normalize_request(
        self, payload: dict[str, Any], idempotency_key: str | None = None
    ) -> dict[str, Any]:
        if not isinstance(payload, dict):
            raise SchedulingError("request body must be an object")
        name = str(payload.get("name") or "").strip()
        if not name or len(name) > 80 or "\n" in name:
            raise SchedulingError("name is required and must be at most 80 characters")
        image = validate_image(str(payload.get("image") or ""))
        gpu_count = int(payload.get("gpu_count", 1))
        if gpu_count < 1 or gpu_count > 6:
            raise SchedulingError("gpu_count must be between 1 and 6")
        explicit = payload.get("gpu_uuids")
        if explicit is not None:
            if not isinstance(explicit, list) or not all(
                isinstance(item, str) for item in explicit
            ):
                raise SchedulingError("gpu_uuids must be a list of strings")
            explicit = sorted(set(explicit))
            if len(explicit) != gpu_count:
                raise SchedulingError("gpu_uuids length must equal gpu_count")
        vcpus = int(payload.get("vcpus", gpu_count * 4))
        memory_mb = int(payload.get("memory_mb", gpu_count * 8192))
        disk_gb = int(payload.get("disk_gb", gpu_count * 40))
        if not (1 <= vcpus <= 256):
            raise SchedulingError("vcpus must be between 1 and 256")
        if not (512 <= memory_mb <= 1_048_576):
            raise SchedulingError("memory_mb must be between 512 and 1048576")
        if not (5 <= disk_gb <= 8192):
            raise SchedulingError("disk_gb must be between 5 and 8192")
        ssh_key = validate_ssh_public_key(str(payload.get("ssh_public_key") or ""))
        env = validate_env(payload.get("env"))
        key = (
            idempotency_key
            or str(payload.get("idempotency_key") or "").strip()
            or f"api-{uuid.uuid4()}"
        )
        if len(key) > 200:
            raise SchedulingError("idempotency key is too long")
        return {
            "owner": str(payload.get("owner") or "internal"),
            "name": name,
            "image": image,
            "gpu_count": gpu_count,
            "gpu_uuids": explicit,
            "vcpus": vcpus,
            "memory_mb": memory_mb,
            "disk_gb": disk_gb,
            "ssh_public_key": ssh_key,
            "env": env,
            "preferred_host": payload.get("preferred_host"),
            "location": payload.get("location"),
            "same_model_only": bool(payload.get("same_model_only", False)),
            "idempotency_key": key,
        }

    def create_instance(
        self, payload: dict[str, Any], idempotency_key: str | None = None
    ) -> dict[str, Any]:
        request = self.normalize_request(payload, idempotency_key)
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                existing = connection.execute(
                    "SELECT instance_id FROM allocations WHERE idempotency_key = ?",
                    (request["idempotency_key"],),
                ).fetchone()
                if existing:
                    return self.get_instance_in_connection(
                        connection, existing["instance_id"]
                    )

                placement = self._select_placement(connection, request)
                now = utc_now()
                instance_id = f"inst-{uuid.uuid4()}"
                allocation_id = f"alloc-{uuid.uuid4()}"
                fence_token = secrets.token_urlsafe(32)
                connection.execute(
                    """
                    INSERT INTO allocations(
                        id, instance_id, host_id, requested_gpu_count,
                        vcpus, memory_mb, disk_gb, image, status,
                        fence_token, idempotency_key, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'RESERVED', ?, ?, ?)
                    """,
                    (
                        allocation_id,
                        instance_id,
                        placement.host_id,
                        request["gpu_count"],
                        request["vcpus"],
                        request["memory_mb"],
                        request["disk_gb"],
                        request["image"],
                        fence_token,
                        request["idempotency_key"],
                        now,
                    ),
                )
                connection.execute(
                    """
                    INSERT INTO instances(
                        id, allocation_id, owner, name, host_id, image,
                        gpu_count, vcpus, memory_mb, disk_gb,
                        ssh_public_key, env_json, status, status_reason,
                        created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?,
                              'PROVISIONING', 'waiting_for_gpu_release', ?, ?)
                    """,
                    (
                        instance_id,
                        allocation_id,
                        request["owner"],
                        request["name"],
                        placement.host_id,
                        request["image"],
                        request["gpu_count"],
                        request["vcpus"],
                        request["memory_mb"],
                        request["disk_gb"],
                        request["ssh_public_key"],
                        json.dumps(request["env"], sort_keys=True),
                        now,
                        now,
                    ),
                )
                for gpu_uuid in placement.gpu_uuids:
                    gpu = connection.execute(
                        "SELECT model, vram_mb, host_id FROM gpus WHERE gpu_uuid = ?",
                        (gpu_uuid,),
                    ).fetchone()
                    connection.execute(
                        """
                        INSERT INTO instance_gpus(
                            instance_id, allocation_id, gpu_uuid,
                            host_id, model, vram_mb
                        ) VALUES (?, ?, ?, ?, ?, ?)
                        """,
                        (
                            instance_id,
                            allocation_id,
                            gpu_uuid,
                            gpu["host_id"],
                            gpu["model"],
                            gpu["vram_mb"],
                        ),
                    )
                    connection.execute(
                        """
                        INSERT INTO gpu_claims(
                            gpu_uuid, allocation_id, instance_id,
                            fence_token, created_at
                        ) VALUES (?, ?, ?, ?, ?)
                        """,
                        (
                            gpu_uuid,
                            allocation_id,
                            instance_id,
                            fence_token,
                            now,
                        ),
                    )
                    connection.execute(
                        "UPDATE gpus SET desired_mining = 0, updated_at = ? WHERE gpu_uuid = ?",
                        (now, gpu_uuid),
                    )
                    transition_gpu(
                        connection,
                        gpu_uuid,
                        "RESERVED",
                        reason="instance reservation",
                        actor=request["owner"],
                        instance_id=instance_id,
                        allocation_id=allocation_id,
                        fence_token=fence_token,
                        timestamp=now,
                    )

                self._enqueue(
                    connection,
                    placement.host_id,
                    "prepare_gpus",
                    idempotency_key=f"prepare:{allocation_id}",
                    allocation_id=allocation_id,
                    instance_id=instance_id,
                    fence_token=fence_token,
                    payload={
                        "allocation_id": allocation_id,
                        "instance_id": instance_id,
                        "gpu_uuids": list(placement.gpu_uuids),
                        "fence_token": fence_token,
                    },
                    now=now,
                )
                add_event(
                    connection,
                    "instance_reserved",
                    f"Reserved {request['gpu_count']} GPU(s) for {request['name']}",
                    host_id=placement.host_id,
                    instance_id=instance_id,
                    detail={
                        "allocation_id": allocation_id,
                        "gpu_uuids": list(placement.gpu_uuids),
                        "mixed_models": placement.mixed_models,
                    },
                )
            return self.get_instance(instance_id)
        finally:
            connection.close()

    def _host_usage(
        self, connection: sqlite3.Connection, host_id: str
    ) -> tuple[int, int, int, int]:
        rows = connection.execute(
            """
            SELECT vcpus, memory_mb, disk_gb
            FROM instances
            WHERE host_id = ? AND status IN (
                'PROVISIONING', 'READY', 'STOPPING', 'STOPPED',
                'STARTING', 'TERMINATING', 'INTERRUPTED'
            )
            """,
            (host_id,),
        ).fetchall()
        return (
            sum(int(row["vcpus"]) for row in rows),
            sum(int(row["memory_mb"]) for row in rows),
            sum(int(row["disk_gb"]) for row in rows),
            len(rows),
        )

    def _host_fits(
        self,
        connection: sqlite3.Connection,
        host: sqlite3.Row,
        request: dict[str, Any],
    ) -> bool:
        used_cpu, used_mem, used_disk, _ = self._host_usage(
            connection, host["host_id"]
        )
        free_cpu = int(host["usable_vcpus"] or 0) - used_cpu
        free_mem = int(host["usable_memory_mb"] or 0) - used_mem
        free_disk = float(host["disk_free_gb"] or 0) - used_disk
        return (
            free_cpu >= request["vcpus"]
            and free_mem >= request["memory_mb"]
            and free_disk >= request["disk_gb"]
        )

    def _available_gpu_rows(
        self,
        connection: sqlite3.Connection,
        request: dict[str, Any],
        now: float,
    ) -> list[sqlite3.Row]:
        timeout = float(self.config.get("heartbeat_timeout_s", 30))
        clauses = [
            "h.status = 'ONLINE'",
            "h.last_seen >= ?",
            "g.commercial_qualified = 1",
            "g.state IN ('AVAILABLE', 'MINING')",
            "g.health_status IN ('ok', 'warning', 'unknown')",
            "c.gpu_uuid IS NULL",
        ]
        params: list[Any] = [now - timeout]
        if request.get("preferred_host"):
            clauses.append("h.host_id = ?")
            params.append(request["preferred_host"])
        if request.get("location"):
            clauses.append("h.location = ?")
            params.append(request["location"])
        rows = connection.execute(
            f"""
            SELECT g.gpu_uuid, g.host_id, g.model, g.vram_mb,
                   h.name AS host_name, h.location, h.usable_vcpus,
                   h.usable_memory_mb, h.disk_free_gb
            FROM gpus g
            JOIN hosts h ON h.host_id = g.host_id
            LEFT JOIN gpu_claims c ON c.gpu_uuid = g.gpu_uuid
            WHERE {' AND '.join(clauses)}
            ORDER BY g.host_id, g.model, g.gpu_uuid
            """,
            params,
        ).fetchall()
        return [row for row in rows if self._host_fits(connection, row, request)]

    def _select_placement(
        self, connection: sqlite3.Connection, request: dict[str, Any]
    ) -> Placement:
        now = utc_now()
        explicit = request.get("gpu_uuids")
        available = self._available_gpu_rows(connection, request, now)
        available_map = {row["gpu_uuid"]: row for row in available}
        if explicit:
            missing = [uuid for uuid in explicit if uuid not in available_map]
            if missing:
                raise ConflictError(
                    "requested GPU(s) unavailable or not commercially qualified: "
                    + ", ".join(missing)
                )
            selected = [available_map[uuid] for uuid in explicit]
            hosts = {row["host_id"] for row in selected}
            if len(hosts) != 1:
                raise SchedulingError("all GPUs must be on the same physical host")
            models = {row["model"] for row in selected}
            if request["same_model_only"] and len(models) != 1:
                raise NoCapacityError("requested GPUs are not the same model")
            host = self._host_row(connection, selected[0]["host_id"])
            if not self._host_fits(connection, host, request):
                raise NoCapacityError("selected host lacks CPU/RAM/disk capacity")
            return Placement(
                host_id=selected[0]["host_id"],
                gpu_uuids=tuple(explicit),
                model=next(iter(models)) if len(models) == 1 else None,
                mixed_models=len(models) > 1,
            )

        by_host_model: dict[tuple[str, str], list[sqlite3.Row]] = {}
        by_host: dict[str, list[sqlite3.Row]] = {}
        for row in available:
            by_host_model.setdefault((row["host_id"], row["model"]), []).append(row)
            by_host.setdefault(row["host_id"], []).append(row)

        candidates: list[tuple[tuple[Any, ...], Placement, int]] = []
        for (host_id, model), gpus in by_host_model.items():
            if len(gpus) < request["gpu_count"]:
                continue
            _, _, _, load = self._host_usage(connection, host_id)
            host = self._host_row(connection, host_id)
            if not self._host_fits(connection, host, request):
                continue
            leftover = len(gpus) - request["gpu_count"]
            chosen = gpus[: request["gpu_count"]]
            score = (
                leftover,
                load,
                -(int(host["usable_vcpus"] or 0)),
                -(int(host["usable_memory_mb"] or 0)),
                host_id,
                model,
            )
            candidates.append(
                (
                    score,
                    Placement(
                        host_id=host_id,
                        gpu_uuids=tuple(row["gpu_uuid"] for row in chosen),
                        model=model,
                        mixed_models=False,
                    ),
                    leftover,
                )
            )

        if candidates:
            candidates.sort(key=lambda item: item[0])
            return candidates[0][1]

        if request["same_model_only"]:
            raise NoCapacityError(
                f"no host has {request['gpu_count']} available GPUs of one model"
            )

        mixed_candidates: list[tuple[tuple[Any, ...], Placement]] = []
        for host_id, gpus in by_host.items():
            if len(gpus) < request["gpu_count"]:
                continue
            host = self._host_row(connection, host_id)
            if not self._host_fits(connection, host, request):
                continue
            _, _, _, load = self._host_usage(connection, host_id)
            chosen = gpus[: request["gpu_count"]]
            score = (
                len(gpus) - request["gpu_count"],
                load,
                -(int(host["usable_vcpus"] or 0)),
                host_id,
            )
            models = {row["model"] for row in chosen}
            mixed_candidates.append(
                (
                    score,
                    Placement(
                        host_id=host_id,
                        gpu_uuids=tuple(row["gpu_uuid"] for row in chosen),
                        model=next(iter(models)) if len(models) == 1 else None,
                        mixed_models=len(models) > 1,
                    ),
                )
            )
        if mixed_candidates:
            mixed_candidates.sort(key=lambda item: item[0])
            return mixed_candidates[0][1]
        raise NoCapacityError(
            f"no single host has {request['gpu_count']} qualified GPU(s) with resources"
        )

    def _host_row(
        self, connection: sqlite3.Connection, host_id: str
    ) -> sqlite3.Row:
        row = connection.execute(
            "SELECT * FROM hosts WHERE host_id = ?", (host_id,)
        ).fetchone()
        if row is None:
            raise SchedulingError(f"unknown host: {host_id}")
        return row

    def _enqueue(
        self,
        connection: sqlite3.Connection,
        host_id: str,
        kind: str,
        *,
        idempotency_key: str,
        payload: dict[str, Any],
        allocation_id: str | None = None,
        instance_id: str | None = None,
        fence_token: str | None = None,
        now: float | None = None,
    ) -> str:
        existing = connection.execute(
            "SELECT id FROM commands WHERE idempotency_key = ?",
            (idempotency_key,),
        ).fetchone()
        if existing:
            return existing["id"]
        command_id = f"cmd-{uuid.uuid4()}"
        timestamp = now or utc_now()
        connection.execute(
            """
            INSERT INTO commands(
                id, host_id, kind, allocation_id, instance_id, fence_token,
                idempotency_key, payload_json, state, available_at, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'pending', ?, ?)
            """,
            (
                command_id,
                host_id,
                kind,
                allocation_id,
                instance_id,
                fence_token,
                idempotency_key,
                json.dumps(payload, sort_keys=True),
                timestamp,
                timestamp,
            ),
        )
        return command_id

    def get_instance_in_connection(
        self, connection: sqlite3.Connection, instance_id: str
    ) -> dict[str, Any]:
        row = connection.execute(
            "SELECT * FROM instances WHERE id = ?", (instance_id,)
        ).fetchone()
        if row is None:
            raise SchedulingError(f"unknown instance: {instance_id}")
        gpus = connection.execute(
            """
            SELECT gpu_uuid, host_id, model, vram_mb
            FROM instance_gpus WHERE instance_id = ?
            ORDER BY gpu_uuid
            """,
            (instance_id,),
        ).fetchall()
        intervals = connection.execute(
            "SELECT started_at, stopped_at FROM usage_intervals WHERE instance_id = ?",
            (instance_id,),
        ).fetchall()
        now = utc_now()
        billable = 0.0
        for interval in intervals:
            end = interval["stopped_at"] if interval["stopped_at"] is not None else now
            billable += max(0.0, float(end) - float(interval["started_at"]))
        ssh_host = row["ssh_host"]
        ssh_port = row["ssh_port"]
        ssh_command = None
        if ssh_host and ssh_port:
            ssh_command = (
                f"ssh -p {ssh_port} -i <private-key-file> "
                f"root@{ssh_host}"
            )
        return {
            "id": row["id"],
            "allocation_id": row["allocation_id"],
            "owner": row["owner"],
            "name": row["name"],
            "host_id": row["host_id"],
            "image": row["image"],
            "gpu_count": row["gpu_count"],
            "gpus": [dict(gpu) for gpu in gpus],
            "vcpus": row["vcpus"],
            "memory_mb": row["memory_mb"],
            "disk_gb": row["disk_gb"],
            "status": row["status"],
            "status_reason": row["status_reason"],
            "ssh": {
                "host": ssh_host,
                "port": ssh_port,
                "user": "root",
                "command": ssh_command,
            },
            "container_name": row["container_name"],
            "created_at": utc_iso(row["created_at"]),
            "provisioning_started_at": utc_iso(row["provisioning_started_at"]),
            "ready_at": utc_iso(row["ready_at"]),
            "stopped_at": utc_iso(row["stopped_at"]),
            "terminated_at": utc_iso(row["terminated_at"]),
            "billable_gpu_seconds": round(billable, 3),
            "error": row["error"],
        }

    def get_instance(self, instance_id: str) -> dict[str, Any]:
        connection = self.database.connect()
        try:
            return self.get_instance_in_connection(connection, instance_id)
        finally:
            connection.close()

