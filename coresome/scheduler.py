from __future__ import annotations

import json
import math
import re
import secrets
import sqlite3
import time
import uuid
from dataclasses import dataclass
from typing import Any

from .cache_reservations import outstanding_cache_bytes, pending_model_evictions
from .common import (
    INSTANCE_ACTIVE_STATES,
    utc_iso,
    utc_now,
    validate_env,
    validate_image,
    validate_ssh_public_key,
)
from .database import Database
from .thermal_policy import admitted, topology_only
from .included_resources import (
    GIB,
    MIN_WORKSPACE_GIB,
    SYSTEM_RAM_POLICY_KEY,
    VCPUS_PER_GPU,
    CPU_FLOOR,
    cpu_range,
    allocatable_storage_bytes,
    effective_at,
    filesystem_reserve,
    included_system_ram_gib,
    workspace_gib_per_gpu,
)
from .state_machine import add_event, transition_gpu
from .template_qualification import (
    registry_digest_from_reference,
    version_in_range,
)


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

    @staticmethod
    def _topology_order(row: sqlite3.Row) -> tuple[Any, ...]:
        try:
            topology = json.loads(row["topology_json"] or "{}")
        except (IndexError, KeyError, json.JSONDecodeError):
            topology = {}
        numa = topology.get("numa_node")
        return (
            numa if isinstance(numa, int) else 9999,
            str(topology.get("pcie_root_port") or ""),
            str(topology.get("pcie_parent") or ""),
            row["gpu_uuid"],
        )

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
        # 256 is the schema safety ceiling. The live, administrator-managed
        # max_gpus_per_allocation policy is enforced inside create_instance
        # after an idempotent replay check.
        maximum_gpus = 256
        if gpu_count < 1 or gpu_count > maximum_gpus:
            raise SchedulingError(
                f"gpu_count must be between 1 and {maximum_gpus}"
            )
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
        storage_gb_value = payload.get("storage_gb", payload.get("disk_gb", gpu_count * 40))
        try:
            storage_gb = float(storage_gb_value)
        except (TypeError, ValueError) as error:
            raise SchedulingError("storage_gb must be numeric") from error
        if not (1 <= vcpus <= 256):
            raise SchedulingError("vcpus must be between 1 and 256")
        if not (512 <= memory_mb <= 1_048_576):
            raise SchedulingError("memory_mb must be between 512 and 1048576")
        if not (5 <= storage_gb <= 8192):
            raise SchedulingError("storage_gb must be between 5 and 8192")
        storage_bytes = int(math.ceil(storage_gb * 1024**3))
        disk_gb = int(math.ceil(storage_gb))
        ssh_key = validate_ssh_public_key(str(payload.get("ssh_public_key") or ""))
        access_path_id = str(payload.get("access_path_id") or "").strip()
        if access_path_id and not re.fullmatch(
            r"[0-9a-f]{32}", access_path_id
        ):
            raise SchedulingError(
                "access_path_id must be 32 lowercase hexadecimal characters"
            )
        if not access_path_id:
            access_path_id = secrets.token_hex(16)
        stop_mode = str(payload.get("stop_mode") or "storage_only")
        if stop_mode not in {"storage_only", "retained_compute"}:
            raise SchedulingError(
                "stop_mode must be storage_only or retained_compute"
            )
        raw_cache_ids = payload.get("model_cache_ids") or []
        if not isinstance(raw_cache_ids, list) or any(
            not isinstance(item, str) for item in raw_cache_ids
        ):
            raise SchedulingError("model_cache_ids must be a list of strings")
        model_cache_ids = sorted(set(raw_cache_ids))
        if len(model_cache_ids) > 8 or any(
            not re.fullmatch(r"[a-z0-9][a-z0-9._-]{1,63}", item)
            for item in model_cache_ids
        ):
            raise SchedulingError("model_cache_ids contains an invalid identifier")
        model_id = str(payload.get("model_id") or "").strip() or None
        if model_id is not None and not re.fullmatch(
            r"[a-z0-9][a-z0-9._-]{1,95}", model_id
        ):
            raise SchedulingError("model_id contains an invalid identifier")
        env = validate_env(payload.get("env"))
        key = (
            idempotency_key
            or str(payload.get("idempotency_key") or "").strip()
            or f"api-{uuid.uuid4()}"
        )
        if len(key) > 200:
            raise SchedulingError("idempotency key is too long")
        qualification = payload.get("template_qualification") or {}
        if not isinstance(qualification, dict):
            raise SchedulingError(
                "template_qualification must be an object"
            )
        if qualification:
            required = {
                "qualification_id",
                "template_id",
                "template_version",
                "cuda_version",
                "gpu_model",
                "gpu_count",
                "driver_min",
                "driver_max_exclusive",
            }
            missing = sorted(
                key for key in required if qualification.get(key) in (None, "")
            )
            if missing:
                raise SchedulingError(
                    "template qualification contract is incomplete: "
                    + ", ".join(missing)
                )
            if int(qualification["gpu_count"]) != gpu_count:
                raise SchedulingError(
                    "template qualification GPU count does not match request"
                )
            if str(qualification.get("image") or "") != image:
                raise SchedulingError(
                    "template qualification image does not match request"
                )
            if qualification.get("signature_required"):
                registry_digest = registry_digest_from_reference(image)
                if registry_digest is None:
                    raise SchedulingError(
                        "signature-qualified templates require an immutable registry digest"
                    )
                if (
                    str(qualification.get("registry_digest") or "")
                    != registry_digest
                ):
                    raise SchedulingError(
                        "template qualification registry digest does not match request"
                    )
                expected_id = str(
                    qualification.get("image_digest") or ""
                )
                if not re.fullmatch(r"sha256:[0-9a-f]{64}", expected_id):
                    raise SchedulingError(
                        "signature-qualified template lacks its expected local image ID"
                    )
                if not qualification.get("sbom_required"):
                    raise SchedulingError(
                        "signature-qualified templates must require SBOM verification"
                    )
        return {
            "owner": str(payload.get("owner") or "internal"),
            "name": name,
            "image": image,
            "gpu_count": gpu_count,
            "gpu_uuids": explicit,
            "vcpus": vcpus,
            "memory_mb": memory_mb,
            "disk_gb": disk_gb,
            "storage_gb": storage_gb,
            "storage_bytes": storage_bytes,
            "ssh_public_key": ssh_key,
            "access_path_id": access_path_id,
            "env": env,
            "preferred_host": payload.get("preferred_host"),
            "location": payload.get("location"),
            "same_model_only": bool(payload.get("same_model_only", False)),
            "template_qualification": qualification,
            "stop_mode": stop_mode,
            "included_resources_effective_at": payload.get("included_resources_effective_at"),
            "adaptive_cpu_effective_at": payload.get("adaptive_cpu_effective_at"),
            SYSTEM_RAM_POLICY_KEY: payload.get(SYSTEM_RAM_POLICY_KEY),
            "model_cache_ids": model_cache_ids,
            "model_id": model_id,
            "require_gpu_sanitization": bool(
                payload.get(
                    "require_gpu_sanitization",
                    self.config.get("require_gpu_sanitization", False),
                )
            ),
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

                policy = self._standard_policy(connection)
                maximum_gpus = int(
                    policy["max_gpus_per_allocation"]
                    if policy is not None
                    and "max_gpus_per_allocation" in policy.keys()
                    else self.config.get("max_gpus_per_allocation", 64)
                )
                if not (1 <= request["gpu_count"] <= maximum_gpus):
                    raise SchedulingError(
                        "gpu_count must be between 1 and "
                        f"{maximum_gpus}"
                    )

                included = effective_at(self.config, utc_now())
                commercial = request["owner"].startswith("customer:")
                if commercial and included != request["included_resources_effective_at"]:
                    raise NoCapacityError("The included resource policy changed. Refresh your quote.")
                adaptive = effective_at(self.config, utc_now(), "adaptive_cpu_effective_at")
                if commercial and included:
                    if adaptive != request["adaptive_cpu_effective_at"]:
                        raise NoCapacityError("The included CPU policy changed. Refresh your quote.")
                    if effective_at(self.config, utc_now(), SYSTEM_RAM_POLICY_KEY) != request[SYSTEM_RAM_POLICY_KEY]:
                        raise NoCapacityError("The included system RAM policy changed. Refresh your quote.")
                    if self.database.backend != "postgresql":
                        raise NoCapacityError("Included workspace reservations require PostgreSQL")
                    if request["stop_mode"] != "storage_only" or not request["gpu_uuids"]:
                        raise SchedulingError("Included resources require an exact GPU set and retained workspace")
                placement = self._select_placement(connection, request)
                self._validate_template_qualification(
                    connection, request, placement
                )
                self._validate_customer_standard_package(
                    connection, request, placement
                )
                now = utc_now()
                reservation_timeout = float(
                    self.config.get("reservation_timeout_s", 300)
                )
                reservation_expires_at = now + max(1.0, reservation_timeout)
                ssh_port = self._reserve_ssh_port(
                    connection, placement.host_id
                )
                instance_id = f"inst-{uuid.uuid4()}"
                allocation_id = f"alloc-{uuid.uuid4()}"
                fence_token = secrets.token_urlsafe(32)
                connection.execute(
                    """
                    INSERT INTO allocations(
                        id, instance_id, host_id, requested_gpu_count,
                        vcpus, memory_mb, disk_gb, storage_bytes, image, status,
                        fence_token, idempotency_key,
                        template_qualification_json, model_cache_json, model_id,
                        created_at,
                        reservation_expires_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'RESERVED', ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        allocation_id,
                        instance_id,
                        placement.host_id,
                        request["gpu_count"],
                        request["vcpus"],
                        request["memory_mb"],
                        request["disk_gb"],
                        request["storage_bytes"],
                        request["image"],
                        fence_token,
                        request["idempotency_key"],
                        json.dumps(
                            request["template_qualification"],
                            sort_keys=True,
                        ),
                        json.dumps(request["model_cache_ids"]),
                        request["model_id"],
                        now,
                        reservation_expires_at,
                    ),
                )
                connection.execute(
                    """
                    INSERT INTO allocation_ports(
                        host_id, port, allocation_id
                    ) VALUES (?, ?, ?)
                    """,
                    (placement.host_id, ssh_port, allocation_id),
                )
                connection.execute(
                    """
                    INSERT INTO instances(
                        id, allocation_id, owner, name, host_id, image,
                        gpu_count, vcpus, memory_mb, disk_gb, storage_bytes,
                        ssh_public_key, access_path_id, env_json, status, status_reason,
                        ssh_port, stop_mode, created_at, updated_at
                        , model_id
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?,
                              'PROVISIONING', 'waiting_for_gpu_release', ?, ?, ?, ?, ?)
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
                        request["storage_bytes"],
                        request["ssh_public_key"],
                        request["access_path_id"],
                        json.dumps(request["env"], sort_keys=True),
                        ssh_port,
                        request["stop_mode"],
                        now,
                        now,
                        request["model_id"],
                    ),
                )
                connection.execute(
                    """
                    INSERT INTO storage_allocations(
                        id, instance_id, host_id, capacity_bytes, state,
                        created_at, updated_at
                    ) VALUES (?, ?, ?, ?, 'ACTIVE', ?, ?)
                    """,
                    (
                        f"storage-{instance_id}",
                        instance_id,
                        placement.host_id,
                        request["storage_bytes"],
                        now,
                        now,
                    ),
                )
                restart_mining_by_gpu: dict[str, bool] = {}
                for gpu_uuid in placement.gpu_uuids:
                    gpu = connection.execute(
                        """
                        SELECT model, vram_mb, host_id, desired_mining
                        FROM gpus WHERE gpu_uuid = ?
                        """,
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
                    restart_mining_by_gpu[gpu_uuid] = bool(
                        gpu["desired_mining"]
                    )
                    connection.execute(
                        """
                        INSERT INTO gpu_claims(
                            gpu_uuid, allocation_id, instance_id,
                            fence_token, created_at, previous_desired_mining
                        ) VALUES (?, ?, ?, ?, ?, ?)
                        """,
                        (
                            gpu_uuid,
                            allocation_id,
                            instance_id,
                            fence_token,
                            now,
                            int(gpu["desired_mining"]),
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
                        "ssh_port": ssh_port,
                        "restart_mining_by_gpu": restart_mining_by_gpu,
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
                        "storage_bytes": request["storage_bytes"],
                        "vcpus": request["vcpus"],
                        "memory_mb": request["memory_mb"],
                        "ssh_port": ssh_port,
                        "reservation_expires_at": utc_iso(
                            reservation_expires_at
                        ),
                    },
                )
            return self.get_instance_in_connection(connection, instance_id)
        finally:
            connection.close()

    def reserve_restart(
        self,
        instance_id: str,
        payload: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Reserve fresh compute for a stopped storage-only instance."""
        payload = payload or {}
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                instance = connection.execute(
                    "SELECT * FROM instances WHERE id = ?", (instance_id,)
                ).fetchone()
                if instance is None:
                    raise SchedulingError(f"unknown instance: {instance_id}")
                if instance["status"] == "STARTING":
                    return self.get_instance_in_connection(
                        connection, instance_id
                    )
                if instance["status"] != "STOPPED":
                    raise ConflictError(
                        f"instance is {instance['status']}, expected STOPPED"
                    )
                if (
                    instance["stop_mode"] != "storage_only"
                    or instance["storage_state"] != "RETAINED"
                ):
                    raise ConflictError(
                        "this instance uses grandfathered retained-compute stop terms"
                    )
                storage = connection.execute(
                    "SELECT * FROM storage_allocations WHERE instance_id = ?",
                    (instance_id,),
                ).fetchone()
                if storage is None or storage["state"] != "RETAINED":
                    raise ConflictError(
                        "retained workspace storage is unavailable"
                    )
                allocation = connection.execute(
                    "SELECT * FROM allocations WHERE id = ?",
                    (instance["allocation_id"],),
                ).fetchone()
                if allocation is None:
                    raise ConflictError("compute allocation record is unavailable")
                previous_models = {
                    str(row["model"])
                    for row in connection.execute(
                        "SELECT DISTINCT model FROM instance_gpus WHERE instance_id = ?",
                        (instance_id,),
                    ).fetchall()
                }
                explicit = payload.get("gpu_uuids")
                if explicit is not None:
                    if not isinstance(explicit, list) or not all(
                        isinstance(item, str) for item in explicit
                    ):
                        raise SchedulingError(
                            "gpu_uuids must be a list of strings"
                        )
                    explicit = sorted(set(explicit))
                request = {
                    "owner": str(instance["owner"]),
                    "name": str(instance["name"]),
                    "image": str(instance["image"]),
                    "gpu_count": int(instance["gpu_count"]),
                    "gpu_uuids": explicit,
                    "vcpus": int(instance["vcpus"]),
                    "memory_mb": int(instance["memory_mb"]),
                    "disk_gb": int(instance["disk_gb"]),
                    "storage_gb": float(instance["storage_bytes"]) / 1024**3,
                    "storage_bytes": int(instance["storage_bytes"]),
                    "ssh_public_key": str(instance["ssh_public_key"]),
                    "access_path_id": str(instance["access_path_id"]),
                    "env": json.loads(instance["env_json"] or "{}"),
                    "preferred_host": str(instance["host_id"]),
                    "same_model_only": len(previous_models) <= 1,
                    "retained_models": previous_models,
                    "storage_already_reserved": True,
                    "template_qualification": json.loads(
                        allocation["template_qualification_json"] or "{}"
                    ),
                    "model_cache_ids": json.loads(
                        allocation["model_cache_json"] or "[]"
                    ),
                    "model_id": instance["model_id"],
                    "stop_mode": "storage_only",
                }
                placement = self._select_placement(connection, request)
                if placement.host_id != str(instance["host_id"]):
                    raise ConflictError(
                        "retained workspaces can start only on their original host"
                    )
                self._validate_template_qualification(
                    connection, request, placement
                )
                self._validate_customer_standard_package(
                    connection, request, placement
                )
                placeholders = ",".join("?" for _ in placement.gpu_uuids)
                selected_models = {
                    str(row["model"])
                    for row in connection.execute(
                        f"SELECT model FROM gpus WHERE gpu_uuid IN ({placeholders})",
                        placement.gpu_uuids,
                    ).fetchall()
                }
                if previous_models and selected_models != previous_models:
                    raise ConflictError(
                        "a changed GPU model requires a re-priced restart confirmation"
                    )
                now = utc_now()
                generation = int(allocation["compute_generation"] or 1) + 1
                fence_token = secrets.token_urlsafe(32)
                reservation_timeout = float(
                    self.config.get("reservation_timeout_s", 300)
                )
                ssh_port = self._reserve_ssh_port(
                    connection, placement.host_id
                )
                connection.execute(
                    """
                    UPDATE allocations
                    SET requested_gpu_count = ?, vcpus = ?, memory_mb = ?,
                        disk_gb = ?, storage_bytes = ?, image = ?,
                        status = 'RESERVED', fence_token = ?,
                        released_at = NULL, error = NULL,
                        compute_generation = ?,
                        reservation_expires_at = ?,
                        provisioning_deadline_at = NULL
                    WHERE id = ?
                    """,
                    (
                        request["gpu_count"],
                        request["vcpus"],
                        request["memory_mb"],
                        request["disk_gb"],
                        request["storage_bytes"],
                        request["image"],
                        fence_token,
                        generation,
                        now + max(1.0, reservation_timeout),
                        allocation["id"],
                    ),
                )
                connection.execute(
                    """
                    INSERT INTO allocation_ports(host_id, port, allocation_id)
                    VALUES (?, ?, ?)
                    """,
                    (placement.host_id, ssh_port, allocation["id"]),
                )
                connection.execute(
                    "DELETE FROM instance_gpus WHERE instance_id = ?",
                    (instance_id,),
                )
                restart_mining_by_gpu: dict[str, bool] = {}
                for gpu_uuid in placement.gpu_uuids:
                    gpu = connection.execute(
                        "SELECT model, vram_mb, host_id, desired_mining FROM gpus WHERE gpu_uuid = ?",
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
                            allocation["id"],
                            gpu_uuid,
                            gpu["host_id"],
                            gpu["model"],
                            gpu["vram_mb"],
                        ),
                    )
                    restart_mining_by_gpu[gpu_uuid] = bool(
                        gpu["desired_mining"]
                    )
                    connection.execute(
                        """
                        INSERT INTO gpu_claims(
                            gpu_uuid, allocation_id, instance_id,
                            fence_token, created_at, previous_desired_mining
                        ) VALUES (?, ?, ?, ?, ?, ?)
                        """,
                        (
                            gpu_uuid,
                            allocation["id"],
                            instance_id,
                            fence_token,
                            now,
                            int(gpu["desired_mining"]),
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
                        reason="retained workspace restart reservation",
                        actor=request["owner"],
                        instance_id=instance_id,
                        allocation_id=allocation["id"],
                        fence_token=fence_token,
                        timestamp=now,
                    )
                connection.execute(
                    """
                    UPDATE instances
                    SET status = 'STARTING', status_reason = 'restart_reserved',
                        ssh_port = ?, container_name = NULL,
                        compute_released_at = NULL, storage_state = 'ACTIVE',
                        compute_generation = ?, updated_at = ?, error = NULL
                    WHERE id = ?
                    """,
                    (ssh_port, generation, now, instance_id),
                )
                connection.execute(
                    """
                    UPDATE storage_allocations
                    SET state = 'ACTIVE', updated_at = ?
                    WHERE instance_id = ? AND state = 'RETAINED'
                    """,
                    (now, instance_id),
                )
                self._enqueue(
                    connection,
                    placement.host_id,
                    "prepare_gpus",
                    idempotency_key=f"prepare:{allocation['id']}:g{generation}",
                    allocation_id=allocation["id"],
                    instance_id=instance_id,
                    fence_token=fence_token,
                    payload={
                        "allocation_id": allocation["id"],
                        "instance_id": instance_id,
                        "gpu_uuids": list(placement.gpu_uuids),
                        "fence_token": fence_token,
                        "ssh_port": ssh_port,
                        "restart_mining_by_gpu": restart_mining_by_gpu,
                        "resume": True,
                        "compute_generation": generation,
                    },
                    now=now,
                )
                add_event(
                    connection,
                    "instance_restart_reserved",
                    f"Reserved new compute for {instance['name']} on its storage host",
                    host_id=placement.host_id,
                    instance_id=instance_id,
                    detail={
                        "gpu_uuids": list(placement.gpu_uuids),
                        "storage_allocation_id": storage["id"],
                        "compute_generation": generation,
                    },
                )
                return self.get_instance_in_connection(
                    connection, instance_id
                )
        finally:
            connection.close()

    def _host_usage(
        self, connection: sqlite3.Connection, host_id: str
    ) -> tuple[int, int, int, int]:
        rows = connection.execute(
            """
            SELECT vcpus, memory_mb, disk_gb, storage_bytes, status,
                   stop_mode
            FROM instances i
            WHERE host_id = ?
              AND (
                  status IN (
                      'PROVISIONING', 'READY', 'STOPPING', 'STOPPED',
                      'STARTING', 'TERMINATING', 'INTERRUPTED'
                  )
                  OR (
                      status IN ('FAILED', 'TERMINATED')
                      AND EXISTS (
                          SELECT 1 FROM gpu_claims c
                          WHERE c.allocation_id = i.allocation_id
                      )
                  )
              )
            """,
            (host_id,),
        ).fetchall()
        compute_rows = [
            row
            for row in rows
            if row["status"] != "STOPPED"
            or row["stop_mode"] != "storage_only"
        ]
        return (
            sum(int(row["vcpus"]) for row in compute_rows),
            sum(int(row["memory_mb"]) for row in compute_rows),
            sum(
                int(row["storage_bytes"] or int(row["disk_gb"]) * 1024**3)
                for row in rows
            ),
            len(rows),
        )

    def _remaining_qualified_gpus(
        self,
        connection: sqlite3.Connection,
        host_id: str,
        *,
        enforce_standard_package: bool = True,
    ) -> int:
        eligible = int(connection.execute(
            """
            SELECT COUNT(*) AS count
            FROM gpus g
            LEFT JOIN gpu_claims c ON c.gpu_uuid = g.gpu_uuid
            JOIN hosts h ON h.host_id = g.host_id
            WHERE g.host_id = ?
              AND h.status = 'ONLINE'
              AND g.commercial_qualified = 1
              AND g.health_status IN ('ok', 'warning', 'unknown')
              AND g.state IN ('AVAILABLE', 'MINING')
              AND c.gpu_uuid IS NULL
              AND NOT EXISTS (
                  SELECT 1
                  FROM agent_local_claims local
                  WHERE local.host_id = g.host_id
                    AND local.gpu_uuid = g.gpu_uuid
                    AND NOT EXISTS (
                        SELECT 1 FROM gpu_claims known
                        WHERE known.gpu_uuid = local.gpu_uuid
                          AND known.allocation_id = local.allocation_id
                    )
              )
            """,
            (host_id,),
        ).fetchone()["count"] or 0)
        # Allocation size is constrained by the requested CPU/RAM/SSD and
        # topology in _host_fits/_select_placement. The legacy single fixed
        # standard package is not used as a hard ceiling on eligible GPUs.
        return eligible

    @staticmethod
    def _standard_policy(
        connection: sqlite3.Connection,
    ) -> sqlite3.Row | None:
        try:
            return connection.execute(
                "SELECT * FROM standard_package_policy WHERE id = 1"
            ).fetchone()
        except sqlite3.OperationalError:
            return None

    @staticmethod
    def _nominal_vram_gib(vram_mb: int) -> int:
        return max(1, int((max(0, vram_mb) + 512) // 1024))

    def _standard_host_capacity(
        self,
        connection: sqlite3.Connection,
        host_id: str,
        policy: sqlite3.Row,
    ) -> int:
        host = connection.execute(
            """
            SELECT usable_vcpus, usable_memory_mb,
                   storage_uncommitted_bytes, disk_free_gb
            FROM hosts WHERE host_id = ?
            """,
            (host_id,),
        ).fetchone()
        if host is None:
            return 0
        gpus = connection.execute(
            """
            SELECT vram_mb, gpu_uuid
            FROM gpus
            WHERE host_id = ?
              AND commercial_qualified = 1
              AND health_status IN ('ok', 'warning', 'unknown')
            ORDER BY vram_mb ASC, gpu_uuid ASC
            """,
            (host_id,),
        ).fetchall()
        usable_cpu = int(host["usable_vcpus"] or 0)
        usable_memory = int(host["usable_memory_mb"] or 0)
        usable_storage = int(host["storage_uncommitted_bytes"] or 0)
        if usable_storage == 0:
            usable_storage = int(float(host["disk_free_gb"] or 0) * 1024**3)
        vcpus_per_gpu = int(policy["vcpus_per_gpu"])
        ram_ratio = float(policy["ram_ratio_to_nominal_vram"])
        storage_per_gpu = int(
            policy["included_storage_gib_per_gpu"]
        ) * 1024**3
        count = 0
        cpu_cost = 0
        memory_cost = 0
        storage_cost = 0
        for gpu in gpus:
            ram_gib = int(
                math.ceil(
                    self._nominal_vram_gib(int(gpu["vram_mb"] or 0))
                    * ram_ratio
                )
            )
            if (
                cpu_cost + vcpus_per_gpu > usable_cpu
                or memory_cost + ram_gib * 1024 > usable_memory
                or storage_cost + storage_per_gpu > usable_storage
            ):
                continue
            count += 1
            cpu_cost += vcpus_per_gpu
            memory_cost += ram_gib * 1024
            storage_cost += storage_per_gpu
        return count

    def _host_fits(
        self,
        connection: sqlite3.Connection,
        host: sqlite3.Row,
        request: dict[str, Any],
    ) -> bool:
        cache_ids = request.get("model_cache_ids") or []
        if cache_ids and pending_model_evictions(connection, host["host_id"]).intersection(cache_ids):
            return False
        used_cpu, used_mem, used_disk, _ = self._host_usage(
            connection, host["host_id"]
        )
        free_cpu = int(host["usable_vcpus"] or 0) - used_cpu
        free_mem = int(host["usable_memory_mb"] or 0) - used_mem
        if effective_at(self.config, utc_now()):
            if effective_at(self.config, utc_now(), "adaptive_cpu_effective_at"):
                _, _, free_cpu = self._adaptive_cpu_capacity(connection, host, used_cpu)
            if request.get("storage_already_reserved"):
                return request["vcpus"] <= free_cpu and request["memory_mb"] <= free_mem
            budget = self.included_storage_budget(connection, host)
            if request.get("included_resources_effective_at"):
                per_gpu = budget.get("included_workspace_gib_per_gpu", 0)
                if per_gpu < MIN_WORKSPACE_GIB:
                    raise NoCapacityError("This host has insufficient SSD capacity after keeping its filesystem reserve.")
                if request["storage_bytes"] != per_gpu * request["gpu_count"] * GIB:
                    raise NoCapacityError("Included SSD capacity changed. Refresh your quote.")
            if request["storage_bytes"] > budget.get("included_allocatable_bytes", 0):
                return False
            if request.get("included_resources_effective_at"):
                if request["memory_mb"] > free_mem and request.get("adaptive_cpu_effective_at"):
                    raise NoCapacityError("This host has insufficient RAM to provide the included allocation for the selected GPUs.")
                return request["vcpus"] <= free_cpu and request["memory_mb"] <= free_mem
        uncommitted = int(host["storage_uncommitted_bytes"] or 0)
        if uncommitted == 0:
            uncommitted = int(float(host["disk_free_gb"] or 0) * 1024**3)
        agent_reserved = int(host["storage_customer_reserved_bytes"] or 0)
        unmaterialized_reserved = max(0, used_disk - agent_reserved)
        free_storage = max(
            0, uncommitted - unmaterialized_reserved - outstanding_cache_bytes(connection, host["host_id"]),
        )
        remaining_gpus = self._remaining_qualified_gpus(
            connection,
            host["host_id"],
            enforce_standard_package=str(request.get("owner") or "").startswith(
                "customer:"
            ),
        )
        requested_gpus = int(request["gpu_count"])
        storage_already_reserved = bool(
            request.get("storage_already_reserved")
        )
        requested_storage = (
            0 if storage_already_reserved else int(request["storage_bytes"])
        )
        if requested_gpus > remaining_gpus:
            return False
        # Preserve enough CPU, RAM and SSD for every remaining GPU to receive
        # the documented minimum safe package. The previous equal-share cap
        # rejected valid standard packages whenever a host had more GPUs.
        standard_policy = self._standard_policy(connection)
        remaining_after = max(0, remaining_gpus - requested_gpus)
        if standard_policy is not None and str(
            request.get("owner") or ""
        ).startswith("customer:"):
            minimum_cpu = int(
                standard_policy["min_vcpus_per_gpu"]
                if "min_vcpus_per_gpu" in standard_policy.keys()
                else 2
            )
            minimum_memory_mb = (
                int(
                    standard_policy["min_memory_gib_per_gpu"]
                    if "min_memory_gib_per_gpu" in standard_policy.keys()
                    else 8
                )
                * 1024
            )
            minimum_storage = (
                int(standard_policy["included_storage_gib_per_gpu"])
                * 1024**3
            )
            cpu_cap = free_cpu - remaining_after * minimum_cpu
            memory_cap = free_mem - remaining_after * minimum_memory_mb
            storage_cap = free_storage - remaining_after * minimum_storage
        else:
            # Non-customer and legacy requests retain the original
            # GPU-proportional fairness limits. Commercial requests use the
            # minimum safe package reserve above so a full host can be rented
            # without permanently reserving a fixed resource bundle.
            fairness = self.config.get("resource_fairness") or {}
            proportional = bool(fairness.get("gpu_proportional", True))
            if proportional and remaining_gpus > 0:
                fraction = min(
                    1.0,
                    max(0.1, float(fairness.get("max_share_fraction", 1.0))),
                )
                cpu_cap = int(
                    free_cpu * requested_gpus / remaining_gpus * fraction
                )
                memory_cap = int(
                    free_mem * requested_gpus / remaining_gpus * fraction
                )
                storage_cap = int(
                    free_storage * requested_gpus / remaining_gpus * fraction
                )
            else:
                cpu_cap = free_cpu
                memory_cap = free_mem
                storage_cap = free_storage
        storage_fits = (
            True
            if storage_already_reserved
            else (
                requested_storage <= free_storage
                and requested_storage <= storage_cap
            )
        )
        return (
            request["vcpus"] <= free_cpu
            and request["vcpus"] <= cpu_cap
            and request["memory_mb"] <= free_mem
            and request["memory_mb"] <= memory_cap
            and storage_fits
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
            "h.scheduling_enabled = 1",
            "h.last_seen >= ?",
            "g.commercial_qualified = 1",
            "g.state IN ('AVAILABLE', 'MINING')",
            "g.health_status IN ('ok', 'warning', 'unknown')",
            "c.gpu_uuid IS NULL",
            """NOT EXISTS (
                SELECT 1
                FROM agent_local_claims local
                WHERE local.host_id = g.host_id
                  AND local.gpu_uuid = g.gpu_uuid
                  AND NOT EXISTS (
                      SELECT 1 FROM gpu_claims known
                      WHERE known.gpu_uuid = local.gpu_uuid
                        AND known.allocation_id = local.allocation_id
                  )
            )""",
        ]
        if request.get("require_gpu_sanitization") or bool(
            self.config.get("require_gpu_sanitization", False)
        ):
            clauses.append("g.sanitization_status = 'sanitization_verified'")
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
                   h.usable_memory_mb, h.disk_free_gb,
                   h.storage_uncommitted_bytes,
                   h.storage_customer_reserved_bytes, g.topology_json
            FROM gpus g
            JOIN hosts h ON h.host_id = g.host_id
            LEFT JOIN gpu_claims c ON c.gpu_uuid = g.gpu_uuid
            WHERE {' AND '.join(clauses)}
            ORDER BY g.host_id, g.model, g.gpu_uuid
            """,
            params,
        ).fetchall()
        rows = [row for row in rows if admitted(json.loads(row["topology_json"] or "{}"), now)]
        if effective_at(self.config, now):
            # Placement checks the complete host row and the storage ledger.
            return rows
        return [row for row in rows if self._host_fits(connection, row, request)]

    def _reserve_ssh_port(
        self, connection: sqlite3.Connection, host_id: str
    ) -> int:
        minimum = int(self.config.get("instance_port_min", 22000))
        maximum = int(self.config.get("instance_port_max", 22999))
        if minimum < 1 or maximum < minimum or maximum > 65535:
            raise SchedulingError("invalid instance SSH port range")
        used = {
            int(row["port"])
            for row in connection.execute(
                """
                SELECT port FROM allocation_ports
                WHERE host_id = ?
                """,
                (host_id,),
            ).fetchall()
        }
        used.update(
            int(row["ssh_port"])
            for row in connection.execute(
                """
                SELECT ssh_port FROM agent_local_claims
                WHERE host_id = ? AND ssh_port IS NOT NULL
                """,
                (host_id,),
            ).fetchall()
        )
        for port in range(minimum, maximum + 1):
            if port not in used:
                return port
        raise NoCapacityError(
            f"host {host_id} has no free instance SSH port"
        )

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

        # Automatic restarts must rank only candidates from the original
        # rental. Best fit alone can prefer an idle but incompatible family.
        # Explicit UUIDs still go through the independent contract checks.
        retained = request.get("retained_models")
        if retained:
            available = [row for row in available if row["model"] in retained]
        same_numa = bool((request.get("template_qualification") or {}).get("require_same_numa"))
        by_host_model: dict[tuple[str, str, int | None], list[sqlite3.Row]] = {}
        by_host: dict[tuple[str, int | None], list[sqlite3.Row]] = {}
        for row in available:
            node = None
            if same_numa:
                try:
                    topology = json.loads(row["topology_json"] or "{}")
                except (TypeError, ValueError):
                    continue
                node = topology.get("numa_node") if isinstance(topology, dict) else None
                if type(node) is not int or node < 0:
                    continue
            by_host_model.setdefault((row["host_id"], row["model"], node), []).append(row)
            by_host.setdefault((row["host_id"], node), []).append(row)

        candidates: list[tuple[tuple[Any, ...], Placement, int]] = []
        for (host_id, model, node), gpus in by_host_model.items():
            if len(gpus) < request["gpu_count"]:
                continue
            _, _, _, load = self._host_usage(connection, host_id)
            host = self._host_row(connection, host_id)
            if not self._host_fits(connection, host, request):
                continue
            leftover = len(gpus) - request["gpu_count"]
            ordered = sorted(gpus, key=self._topology_order)
            chosen = ordered[: request["gpu_count"]]
            score = (
                leftover,
                load,
                -(int(host["usable_vcpus"] or 0)),
                -(int(host["usable_memory_mb"] or 0)),
                host_id,
                model,
                node,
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
            reason = " on one NUMA node" if same_numa else ""
            raise NoCapacityError(f"no host has {request['gpu_count']} available GPUs of one model{reason}")

        mixed_candidates: list[tuple[tuple[Any, ...], Placement]] = []
        for (host_id, node), gpus in by_host.items():
            if len(gpus) < request["gpu_count"]:
                continue
            host = self._host_row(connection, host_id)
            if not self._host_fits(connection, host, request):
                continue
            _, _, _, load = self._host_usage(connection, host_id)
            ordered = sorted(gpus, key=self._topology_order)
            chosen = ordered[: request["gpu_count"]]
            score = (
                len(gpus) - request["gpu_count"],
                load,
                -(int(host["usable_vcpus"] or 0)),
                host_id,
                node,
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

    def _validate_customer_standard_package(
        self,
        connection: sqlite3.Connection,
        request: dict[str, Any],
        placement: Placement,
    ) -> None:
        if not str(request.get("owner") or "").startswith("customer:"):
            return
        if request.get("storage_already_reserved") and effective_at(self.config, utc_now()):
            return
        gpu_count = int(request["gpu_count"])
        placeholders = ",".join("?" for _ in placement.gpu_uuids)
        rows = connection.execute(
            f"SELECT model, vram_mb FROM gpus WHERE gpu_uuid IN ({placeholders})",
            placement.gpu_uuids,
        ).fetchall()
        if request.get("included_resources_effective_at"):
            fixed_ram = 1024 * sum(
                included_system_ram_gib(
                    placement.host_id, row["model"], int(row["vram_mb"]),
                    bool(request.get(SYSTEM_RAM_POLICY_KEY)),
                )
                for row in rows
            )
            cpu_per_gpu = VCPUS_PER_GPU
            if request.get("adaptive_cpu_effective_at"):
                host = self._host_row(connection, placement.host_id)
                budget = self.included_storage_budget(connection, host)
                if budget.get("cpu_policy_version"):
                    minimum, _, maximum = cpu_range(
                        budget["free_vcpus"], len(budget["included_eligible_gpu_uuids"]), gpu_count
                    )
                    if not minimum <= request["vcpus"] <= maximum:
                        raise NoCapacityError("The host CPU range changed. Refresh your quote.")
                    if request["memory_mb"] != fixed_ram:
                        raise SchedulingError("Included RAM must match the selected GPUs")
                    return
                cpu_per_gpu, _, _ = self._adaptive_cpu_capacity(connection, host, 0)
            if request["vcpus"] != cpu_per_gpu * gpu_count or request["memory_mb"] != fixed_ram:
                raise SchedulingError("Included CPU and RAM must match the host package for the selected GPUs")
            return
        policy = self._standard_policy(connection)
        if policy is None:
            return
        expected_vcpus = gpu_count * int(policy["vcpus_per_gpu"])
        minimum_vcpus = gpu_count * int(
            policy["min_vcpus_per_gpu"]
            if "min_vcpus_per_gpu" in policy.keys()
            else 2
        )
        if not (minimum_vcpus <= int(request["vcpus"]) <= expected_vcpus):
            raise SchedulingError(
                f"customer vCPU allocation must be between {minimum_vcpus} "
                f"and {expected_vcpus}"
            )
        ratio = float(policy["ram_ratio_to_nominal_vram"])
        expected_memory = 0
        for row in rows:
            nominal = self._nominal_vram_gib(int(row["vram_mb"] or 0))
            expected_memory += int(math.ceil(nominal * ratio)) * 1024
        minimum_memory = (
            gpu_count
            * int(
                policy["min_memory_gib_per_gpu"]
                if "min_memory_gib_per_gpu" in policy.keys()
                else 8
            )
            * 1024
        )
        if not (minimum_memory <= int(request["memory_mb"]) <= expected_memory):
            raise SchedulingError(
                f"customer memory allocation must be between {minimum_memory} "
                f"and {expected_memory} MiB"
            )
        included_storage = (
            gpu_count
            * int(policy["included_storage_gib_per_gpu"])
            * 1024**3
        )
        if int(request["storage_bytes"]) < included_storage:
            raise SchedulingError(
                "customer standard package includes at least "
                f"{gpu_count * int(policy['included_storage_gib_per_gpu'])} GiB storage"
            )

    def _adaptive_cpu_capacity(
        self, connection: sqlite3.Connection, host: sqlite3.Row, used_cpu: int
    ) -> tuple[int, int, int]:
        """Limit committed CPU and calculate a stable entitlement for this host."""
        gpu_count = int(connection.execute(
            """SELECT COUNT(*) AS count FROM gpus
               WHERE host_id = ? AND commercial_qualified = 1
                 AND health_status IN ('ok', 'warning', 'unknown')""",
            (host["host_id"],),
        ).fetchone()["count"])
        # Keep a whole extra vCPU available for ordinary host activity.
        reserve = max(0, int(self.config.get("host_vcpu_reserve", 4))) + 1
        sustainable = max(0, int(host["cpu_threads"] or 0) - reserve)
        per_gpu = min(VCPUS_PER_GPU, sustainable // gpu_count) if gpu_count else 0
        live = int(host["usable_vcpus"] or 0)
        metadata = json.loads(host["metadata_json"] or "{}")
        if "cpu_pressure" in metadata:
            # Charge new reservations immediately, including requests committed
            # since the last heartbeat. Discount only sustained CPU time already
            # counted in host utilization for the same still-running allocation.
            covered = 0
            samples = metadata.get("allocation_cpu") or {}
            if used_cpu and samples:
                for row in connection.execute(
                    "SELECT allocation_id, vcpus FROM instances WHERE host_id=? AND status='READY'",
                    (host["host_id"],),
                ).fetchall():
                    history = samples.get(row["allocation_id"], [])
                    if history and history[-1][0] - history[0][0] >= 60:
                        covered += min(int(row["vcpus"]), int(min(x[1] for x in history)))
            free = max(0, min(sustainable, live + covered) - used_cpu) if live else 0
        else:
            free = max(0, min(sustainable - used_cpu, live))
        return per_gpu, sustainable, free

    def included_storage_budget(
        self, connection: sqlite3.Connection, host: sqlite3.Row
    ) -> dict[str, Any]:
        activated = effective_at(self.config, utc_now())
        if not activated:
            return {}
        sample = json.loads(host["workspace_filesystem_json"] or "{}")
        total = int(sample.get("total_bytes", 0))
        available = int(sample.get("available_bytes", 0))
        materialized = sample.get("materialized_by_instance", {})
        reservations = connection.execute(
            """SELECT instance_id, capacity_bytes FROM storage_allocations
               WHERE host_id = ? AND released_at IS NULL AND state <> 'RELEASED'""",
            (host["host_id"],),
        ).fetchall()
        outstanding = sum(
            max(0, int(row["capacity_bytes"]) - materialized.get(row["instance_id"], 0))
            for row in reservations
        )
        infrastructure = int(float(self.config.get(
            "storage_infrastructure_reserve_gb", self.config.get("host_disk_reserve_gb", 50)
        )) * GIB)
        fresh = (
            self.database.backend == "postgresql"
            and host["scheduling_enabled"]
            and host["status"] == "ONLINE"
            and float(host["last_seen"] or 0) >= utc_now() - float(self.config.get("heartbeat_timeout_s", 30))
        )
        cache_outstanding = outstanding_cache_bytes(connection, host["host_id"])
        budget = allocatable_storage_bytes(
            total, available, infrastructure, outstanding + cache_outstanding,
        ) if fresh else 0
        used_cpu, used_memory, _, _ = self._host_usage(connection, host["host_id"])
        free_cpu = max(0, int(host["usable_vcpus"] or 0) - used_cpu)
        free_memory = max(0, int(host["usable_memory_mb"] or 0) - used_memory)
        adaptive = effective_at(self.config, utc_now(), "adaptive_cpu_effective_at")
        per_gpu_cpu = VCPUS_PER_GPU
        ram_policy = effective_at(self.config, utc_now(), SYSTEM_RAM_POLICY_KEY)
        sustainable_cpu = int(host["usable_vcpus"] or 0)
        if adaptive:
            per_gpu_cpu, sustainable_cpu, free_cpu = self._adaptive_cpu_capacity(
                connection, host, used_cpu
            )
        pressure = json.loads(host["metadata_json"] or "{}").get("cpu_pressure") if adaptive else None
        dynamic = isinstance(pressure, dict)
        eligible = [
            row for row in self._available_gpu_rows(
                connection, {"preferred_host": host["host_id"]}, utc_now()
            )
            if 0 < (CPU_FLOOR if dynamic else per_gpu_cpu) <= free_cpu
            and free_memory >= 1024 * included_system_ram_gib(
                host["host_id"], row["model"], int(row["vram_mb"]), bool(ram_policy)
            )
        ] if fresh else []
        if dynamic:
            _, per_gpu_cpu, _ = cpu_range(free_cpu, len(eligible), 1)
        return {
            "cpu_policy_version": 2 if dynamic else None,
            "cpu_pressure": pressure,
            "reserved_vcpus": used_cpu,
            "included_resources_effective_at": activated,
            "adaptive_cpu_effective_at": adaptive,
            SYSTEM_RAM_POLICY_KEY: ram_policy,
            "included_vcpus_per_gpu": per_gpu_cpu,
            "sustainable_vcpus": sustainable_cpu,
            "workspace_filesystem_total_bytes": total,
            "workspace_filesystem_available_bytes": available,
            "mandatory_reserve_bytes": filesystem_reserve(total),
            "workspace_outstanding_bytes": outstanding,
            "cache_outstanding_bytes": cache_outstanding,
            "included_allocatable_bytes": budget,
            "included_workspace_gib_per_gpu": workspace_gib_per_gpu(budget, len(eligible)),
            "included_eligible_gpu_uuids": [row["gpu_uuid"] for row in eligible],
            "free_vcpus": free_cpu,
            "free_memory_mb": free_memory,
        }

    def _validate_template_qualification(
        self,
        connection: sqlite3.Connection,
        request: dict[str, Any],
        placement: Placement,
    ) -> None:
        contract = request.get("template_qualification") or {}
        if not contract:
            return
        for field in ("vcpus", "memory_mb", "storage_bytes"):
            if int(request[field]) < int(contract.get("min_" + field) or 0):
                raise SchedulingError(f"Allocation is below the qualified {field} minimum")
        if int(contract.get("gpu_count") or 0) != len(placement.gpu_uuids):
            raise SchedulingError(
                "template qualification GPU count does not match placement"
            )
        placeholders = ",".join("?" for _ in placement.gpu_uuids)
        rows = connection.execute(
            f"""
            SELECT gpu_uuid, model, driver_version, topology_json
            FROM gpus
            WHERE gpu_uuid IN ({placeholders})
            """,
            placement.gpu_uuids,
        ).fetchall()
        if len(rows) != len(placement.gpu_uuids):
            raise SchedulingError(
                "template qualification could not resolve every selected GPU"
            )
        expected_model = str(contract["gpu_model"])
        mixed_scope = expected_model == "__MIXED__"
        allowed_models = (
            {str(item) for item in contract.get("gpu_models") or []}
            if mixed_scope
            else {expected_model}
        )
        if mixed_scope and not allowed_models:
            raise SchedulingError(
                "mixed GPU qualification lacks its allowed model set"
            )
        if any(str(row["model"]) not in allowed_models for row in rows):
            raise SchedulingError(
                "selected GPU family differs from the qualified template scope"
            )
        for row in rows:
            if not version_in_range(
                row["driver_version"],
                contract["driver_min"],
                contract["driver_max_exclusive"],
            ):
                raise SchedulingError(
                    "selected NVIDIA driver is outside the qualified template range"
                )
        shared_pcie = False
        shared_iommu = False
        topologies = [
            json.loads(row["topology_json"] or "{}") for row in rows
        ]
        seen_parents: set[str] = set()
        seen_roots: set[str] = set()
        seen_iommu: set[str] = set()
        for topology in topologies:
            parent = str(topology.get("pcie_parent") or "")
            root = str(topology.get("pcie_root_port") or "")
            iommu = topology.get("iommu_group")
            if parent and parent in seen_parents:
                shared_pcie = True
            if root and root in seen_roots:
                shared_pcie = True
            if iommu is not None and str(iommu) in seen_iommu:
                shared_iommu = True
            if parent:
                seen_parents.add(parent)
            if root:
                seen_roots.add(root)
            if iommu is not None:
                seen_iommu.add(str(iommu))
        if shared_pcie and not bool(contract.get("allow_shared_pcie")):
            raise SchedulingError(
                "selected GPU topology shares PCIe ancestry and is not qualified"
            )
        if shared_iommu and not bool(contract.get("allow_shared_iommu")):
            raise SchedulingError(
                "selected GPU topology shares an IOMMU group and is not qualified"
            )
        if contract.get("require_same_numa"):
            nodes = [
                topology.get("numa_node") for topology in topologies
            ]
            if (
                any(
                    isinstance(node, bool)
                    or not isinstance(node, int)
                    or node < 0
                    for node in nodes
                )
                or len(set(nodes)) != 1
            ):
                raise SchedulingError(
                    "selected GPUs are not on one NUMA node as required by the qualification"
                )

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
        allocation = connection.execute(
            """
            SELECT reservation_expires_at, provisioning_deadline_at,
                   compute_generation, model_cache_json,
                   model_id, status AS allocation_status
            FROM allocations WHERE id = ?
            """,
            (row["allocation_id"],),
        ).fetchone()
        storage_allocation = connection.execute(
            "SELECT * FROM storage_allocations WHERE instance_id = ?",
            (instance_id,),
        ).fetchone()
        gpus = connection.execute(
            """
            SELECT ig.gpu_uuid, ig.host_id, ig.model, ig.vram_mb,
                   g.topology_json
            FROM instance_gpus ig
            JOIN gpus g ON g.gpu_uuid = ig.gpu_uuid
            WHERE ig.instance_id = ?
            ORDER BY ig.gpu_uuid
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
            "gpus": [
                {
                    "gpu_uuid": gpu["gpu_uuid"],
                    "host_id": gpu["host_id"],
                    "model": gpu["model"],
                    "vram_mb": gpu["vram_mb"],
                    "topology": topology_only(json.loads(gpu["topology_json"] or "{}")),
                }
                for gpu in gpus
            ],
            "vcpus": row["vcpus"],
            "memory_mb": row["memory_mb"],
            "disk_gb": row["disk_gb"],
            "storage_bytes": row["storage_bytes"],
            "storage_gb": row["storage_bytes"] / 1024**3,
            "storage_state": row["storage_state"],
            "stop_mode": row["stop_mode"],
            "storage_allocation": (
                {
                    "id": storage_allocation["id"],
                    "host_id": storage_allocation["host_id"],
                    "capacity_bytes": storage_allocation["capacity_bytes"],
                    "state": storage_allocation["state"],
                    "created_at": utc_iso(storage_allocation["created_at"]),
                    "updated_at": utc_iso(storage_allocation["updated_at"]),
                    "released_at": utc_iso(storage_allocation["released_at"]),
                }
                if storage_allocation is not None
                else None
            ),
            "status": row["status"],
            "status_reason": row["status_reason"],
            "compute_generation": row["compute_generation"],
            "model_cache_ids": json.loads(
                allocation["model_cache_json"] or "[]"
                if allocation is not None
                else "[]"
            ),
            "model_id": row["model_id"] or allocation["model_id"],
            "compute_released_at": utc_iso(row["compute_released_at"]),
            "storage_released_at": utc_iso(row["storage_released_at"]),
            "ssh": {
                "host": ssh_host,
                "port": ssh_port,
                "user": "root",
                "command": ssh_command,
                "host_key_fingerprint": row[
                    "ssh_host_key_fingerprint"
                ],
            },
            "container_name": row["container_name"],
            "access_path_id": row["access_path_id"],
            "created_at": utc_iso(row["created_at"]),
            "provisioning_started_at": utc_iso(row["provisioning_started_at"]),
            "reservation_expires_at": utc_iso(
                allocation["reservation_expires_at"]
                if allocation is not None
                else None
            ),
            "provisioning_deadline_at": utc_iso(
                allocation["provisioning_deadline_at"]
                if allocation is not None
                else None
            ),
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

