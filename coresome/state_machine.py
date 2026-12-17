from __future__ import annotations

import sqlite3
from typing import Any

from .common import GPU_STATES, utc_now


ALLOWED_GPU_TRANSITIONS: dict[str, set[str]] = {
    "AVAILABLE": {
        "MINING",
        "RESERVED",
        "MAINTENANCE",
        "UNHEALTHY",
        "OFFLINE",
    },
    "MINING": {
        "AVAILABLE",
        "RESERVED",
        "MAINTENANCE",
        "UNHEALTHY",
        "OFFLINE",
    },
    "RESERVED": {
        "PROVISIONING",
        "MINING",
        "AVAILABLE",
        "CLEANING",
        "MAINTENANCE",
        "UNHEALTHY",
        "OFFLINE",
    },
    "PROVISIONING": {
        "RENTED",
        "MINING",
        "AVAILABLE",
        "CLEANING",
        "MAINTENANCE",
        "UNHEALTHY",
        "OFFLINE",
    },
    "RENTED": {
        "CLEANING",
        "MAINTENANCE",
        "UNHEALTHY",
        "OFFLINE",
    },
    "CLEANING": {
        "MINING",
        "AVAILABLE",
        "RESERVED",
        "MAINTENANCE",
        "UNHEALTHY",
        "OFFLINE",
    },
    "MAINTENANCE": {
        "AVAILABLE",
        "MINING",
        "UNHEALTHY",
        "OFFLINE",
    },
    "UNHEALTHY": {
        "MAINTENANCE",
        "OFFLINE",
    },
    "OFFLINE": {
        "MINING",
        "AVAILABLE",
        "MAINTENANCE",
        "UNHEALTHY",
    },
}


class InvalidTransition(RuntimeError):
    pass


def transition_gpu(
    connection: sqlite3.Connection,
    gpu_uuid: str,
    new_state: str,
    *,
    reason: str,
    actor: str,
    instance_id: str | None = None,
    allocation_id: str | None = None,
    fence_token: str | None = None,
    timestamp: float | None = None,
) -> bool:
    if new_state not in GPU_STATES:
        raise InvalidTransition(f"unknown GPU state: {new_state}")
    row = connection.execute(
        "SELECT state FROM gpus WHERE gpu_uuid = ?", (gpu_uuid,)
    ).fetchone()
    if row is None:
        raise InvalidTransition(f"unknown GPU: {gpu_uuid}")
    previous = row["state"]
    if previous == new_state:
        return False
    if new_state not in ALLOWED_GPU_TRANSITIONS[previous]:
        raise InvalidTransition(
            f"illegal GPU transition {gpu_uuid}: {previous} -> {new_state}"
        )
    now = timestamp or utc_now()
    connection.execute(
        "UPDATE gpus SET state = ?, updated_at = ? WHERE gpu_uuid = ?",
        (new_state, now, gpu_uuid),
    )
    connection.execute(
        """
        INSERT INTO gpu_state_events(
            gpu_uuid, from_state, to_state, reason, actor,
            instance_id, allocation_id, fence_token, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            gpu_uuid,
            previous,
            new_state,
            reason,
            actor,
            instance_id,
            allocation_id,
            fence_token,
            now,
        ),
    )
    return True


def add_event(
    connection: sqlite3.Connection,
    kind: str,
    message: str,
    *,
    severity: str = "info",
    host_id: str | None = None,
    gpu_uuid: str | None = None,
    instance_id: str | None = None,
    detail: dict[str, Any] | None = None,
) -> None:
    import json

    connection.execute(
        """
        INSERT INTO system_events(
            created_at, severity, kind, host_id, gpu_uuid, instance_id,
            message, detail_json
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            utc_now(),
            severity,
            kind,
            host_id,
            gpu_uuid,
            instance_id,
            message,
            json.dumps(detail or {}, sort_keys=True),
        ),
    )

