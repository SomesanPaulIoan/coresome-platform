from __future__ import annotations

import copy
import json
import os
import threading
import time
from pathlib import Path
from typing import Any, Callable

from .common import atomic_write_json, load_json


class AgentState:
    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self.lock = threading.RLock()
        self.data = load_json(
            self.path,
            {
                "allocations": {},
                "gpu_claims": {},
                "processed_commands": {},
                "runtime": {},
            },
        )
        self.data.setdefault("allocations", {})
        self.data.setdefault("gpu_claims", {})
        self.data.setdefault("processed_commands", {})
        self.data.setdefault("runtime", {})
        self._rebuild_claims()

    def _rebuild_claims(self) -> None:
        claims: dict[str, str] = {}
        for allocation_id, allocation in self.data["allocations"].items():
            if allocation.get("desired_state") in {
                "TERMINATED",
                "STOPPED_STORAGE",
            }:
                continue
            for gpu_uuid in allocation.get("gpu_uuids", []):
                existing = claims.get(gpu_uuid)
                if existing and existing != allocation_id:
                    raise RuntimeError(
                        f"local state has conflicting claims for {gpu_uuid}"
                    )
                claims[gpu_uuid] = allocation_id
        self.data["gpu_claims"] = claims

    def _save_locked(self) -> None:
        atomic_write_json(self.path, self.data, mode=0o600)

    def snapshot(self) -> dict[str, Any]:
        with self.lock:
            return copy.deepcopy(self.data)

    def mutate(self, callback: Callable[[dict[str, Any]], Any]) -> Any:
        with self.lock:
            result = callback(self.data)
            self._rebuild_claims()
            self._save_locked()
            return copy.deepcopy(result)

    def allocation(self, allocation_id: str) -> dict[str, Any] | None:
        with self.lock:
            value = self.data["allocations"].get(allocation_id)
            return copy.deepcopy(value) if value else None

    def put_allocation(self, allocation_id: str, record: dict[str, Any]) -> None:
        def apply(data: dict[str, Any]) -> None:
            data["allocations"][allocation_id] = copy.deepcopy(record)

        self.mutate(apply)

    def set_desired_state(self, allocation_id: str, state: str) -> None:
        def apply(data: dict[str, Any]) -> None:
            if allocation_id in data["allocations"]:
                data["allocations"][allocation_id]["desired_state"] = state
                data["allocations"][allocation_id]["updated_at"] = time.time()

        self.mutate(apply)

    def remove_allocation(self, allocation_id: str) -> None:
        def apply(data: dict[str, Any]) -> None:
            data["allocations"].pop(allocation_id, None)

        self.mutate(apply)

    def claim_owner(self, gpu_uuid: str) -> str | None:
        with self.lock:
            return self.data["gpu_claims"].get(gpu_uuid)

    def local_claims(self) -> list[dict[str, Any]]:
        with self.lock:
            claims: list[dict[str, Any]] = []
            for allocation_id, allocation in self.data["allocations"].items():
                if allocation.get("desired_state") in {
                    "TERMINATED",
                    "STOPPED_STORAGE",
                }:
                    continue
                claims.append(
                    {
                        "allocation_id": allocation_id,
                        "instance_id": allocation.get("instance_id"),
                        "gpu_uuids": sorted(
                            allocation.get("gpu_uuids") or []
                        ),
                        "desired_state": allocation.get("desired_state"),
                        "ssh_port": allocation.get("ssh_port"),
                        "prepared": bool(allocation.get("prepared")),
                    }
                )
            return claims

    def processed(self, idempotency_key: str) -> dict[str, Any] | None:
        with self.lock:
            value = self.data["processed_commands"].get(idempotency_key)
            return copy.deepcopy(value) if value else None

    def record_processed(
        self,
        idempotency_key: str,
        command_id: str,
        success: bool,
        result: dict[str, Any] | None,
        error: str | None,
    ) -> None:
        def apply(data: dict[str, Any]) -> None:
            data["processed_commands"][idempotency_key] = {
                "command_id": command_id,
                "success": success,
                "result": result or {},
                "error": error,
                "processed_at": time.time(),
            }
            if len(data["processed_commands"]) > 1000:
                ordered = sorted(
                    data["processed_commands"].items(),
                    key=lambda item: item[1].get("processed_at", 0),
                    reverse=True,
                )[:1000]
                data["processed_commands"] = dict(ordered)

        self.mutate(apply)

