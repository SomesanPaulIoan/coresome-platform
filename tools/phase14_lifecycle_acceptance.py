#!/usr/bin/env python3
"""Complete Phase 14 lifecycle, persistence and restoration acceptance."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import secrets
import shutil
import tempfile
import time
import urllib.parse
from pathlib import Path
from typing import Any

from phase14_full_fleet_acceptance import (
    AcceptanceError,
    Bridge,
    PLAN,
    all_fleet_health,
    billing_summary,
    control_state,
    current_offers,
    deploy_spec,
    financial_database_state,
    mapping_for,
    offer_for,
    register_ssh_key,
    revoke_ssh_key,
    scan_public_ssh_host,
    ssh_instance,
    terminate_instance,
    terminate_many,
    transient_bridge_error,
    wait_file_bytes,
    write_evidence,
)


SELECTED_KEYS = ("r1-01", "r2-01", "r2-02", "r3-01", "r4-01")
SPECS = tuple(next(spec for spec in PLAN if spec["key"] == key) for key in SELECTED_KEYS)
HOST_COUNTS = {"rig1": 1, "rig2": 2, "rig3": 1, "rig4": 1}


def get_instance(bridge: Bridge, deployment_id: str) -> dict[str, Any]:
    last_error: BaseException | None = None
    for attempt in range(8):
        try:
            status, payload, _ = bridge.call(
                "GET",
                f"/api/v1/instances/{urllib.parse.quote(deployment_id)}",
                timeout=45,
            )
            if status == 200:
                return payload
            if status in {404, 409}:
                raise AcceptanceError(f"instance detail failed HTTP {status}")
            last_error = AcceptanceError(f"instance detail failed HTTP {status}")
        except AcceptanceError as error:
            last_error = error
        if attempt < 7:
            time.sleep(1 + min(attempt, 4))
    raise AcceptanceError(
        f"instance detail unavailable after retries: {type(last_error).__name__}"
    )


def wait_status_retry(
    bridge: Bridge,
    deployment_id: str,
    wanted: set[str],
    *,
    timeout: float = 600,
) -> dict[str, Any]:
    deadline = time.monotonic() + timeout
    last: dict[str, Any] = {}
    while time.monotonic() < deadline:
        last = get_instance(bridge, deployment_id)
        current = str(last.get("status") or "")
        if current in wanted:
            return last
        if current in {"FAILED", "TERMINATED"} and current not in wanted:
            raise AcceptanceError(
                f"instance entered {current}: {last.get('status_reason')}"
            )
        time.sleep(1)
    raise TimeoutError(
        f"instance did not reach {sorted(wanted)}: {last.get('status')}"
    )


def request_lifecycle_action(
    bridge: Bridge, deployment_id: str, action: str
) -> None:
    if action not in {"stop", "start"}:
        raise ValueError("unsupported lifecycle action")
    committed_states = (
        {"STOPPING", "STOPPED"}
        if action == "stop"
        else {"STARTING", "READY"}
    )
    last_error: BaseException | None = None
    for attempt in range(6):
        try:
            status, payload = bridge.dashboard_write(
                "POST",
                f"/api/v1/instances/{urllib.parse.quote(deployment_id)}/{action}",
                {},
                allow_error=True,
                timeout=60,
            )
            if status in {200, 202}:
                return
            if status not in {409, 500, 502, 503, 504}:
                raise AcceptanceError(
                    f"{action} failed HTTP {status}: {payload.get('error') or payload.get('message') or ''}"
                )
            last_error = AcceptanceError(f"{action} failed HTTP {status}")
        except AcceptanceError as error:
            if not transient_bridge_error(error):
                raise
            last_error = error
        try:
            current = str(get_instance(bridge, deployment_id).get("status") or "")
            if current in committed_states:
                return
        except AcceptanceError as error:
            last_error = error
        if attempt < 5:
            time.sleep(2 + attempt)
    raise AcceptanceError(
        f"{action} request did not commit after retries: {type(last_error).__name__}"
    )


def request_restart(bridge: Bridge, deployment_id: str) -> None:
    last_error: BaseException | None = None
    for attempt in range(6):
        try:
            status, payload = bridge.dashboard_write(
                "POST",
                f"/api/v1/instances/{urllib.parse.quote(deployment_id)}/restart",
                {},
                allow_error=True,
                timeout=60,
            )
            if status in {200, 202}:
                return
            if status not in {409, 500, 502, 503, 504}:
                raise AcceptanceError(
                    f"restart failed HTTP {status}: {payload.get('error') or payload.get('message') or ''}"
                )
            last_error = AcceptanceError(f"restart failed HTTP {status}")
        except AcceptanceError as error:
            if not transient_bridge_error(error):
                raise
            last_error = error
        try:
            if str(get_instance(bridge, deployment_id).get("status") or "") != "READY":
                return
        except AcceptanceError as error:
            last_error = error
        if attempt < 5:
            time.sleep(2 + attempt)
    raise AcceptanceError(
        f"restart request did not commit after retries: {type(last_error).__name__}"
    )


def miner_for_gpu(gpu_uuid: str) -> str:
    return "coresome-pearl-" + gpu_uuid.removeprefix("GPU-")[:8]


def assert_unrelated_containers(
    before: dict[str, dict[str, Any]],
    after: dict[str, dict[str, Any]],
    active_ids: list[str],
    mappings: dict[str, dict[str, Any]],
    excluded: str,
) -> None:
    after_ids = {
        item["name"]: item["id"]
        for data in after.values()
        for item in data["customer_containers"]
    }
    for instance_id in active_ids:
        if instance_id == excluded:
            continue
        name = mappings[instance_id]["container_name"]
        expected = (
            item["id"]
            for data in before.values()
            for item in data["customer_containers"]
            if item["name"] == name
        )
        if after_ids.get(name) != next(expected, None):
            raise AcceptanceError("an unrelated customer container was interrupted")


def verify_workspace_file(
    bridge: Bridge,
    deployment_id: str,
    path: str,
    marker: bytes,
) -> None:
    csrf = bridge.open_files_session(deployment_id)
    wait_file_bytes(bridge, deployment_id, csrf, path, marker)


def verify_ssh_file(
    key: Path,
    known_hosts: Path,
    instance: dict[str, Any],
    path: str,
    marker: bytes,
) -> None:
    output = ssh_instance(
        key,
        known_hosts,
        instance,
        f"sha256sum /workspace/{path.lstrip('/')}",
        timeout=45,
        attempts=4,
    ).stdout.split()[0]
    if output != hashlib.sha256(marker).hexdigest():
        raise AcceptanceError("workspace checksum differs over public SSH")


def stop_start_instance(
    bridge: Bridge,
    key: Path,
    known_hosts: Path,
    deployment_id: str,
    marker: bytes,
    file_path: str,
    active_ids: list[str],
    mappings: dict[str, dict[str, Any]],
    rate_by_id: dict[str, float],
) -> dict[str, Any]:
    target_mapping = mappings[deployment_id]
    released_uuid = target_mapping["gpu_uuids"][0]
    before_health = all_fleet_health()
    request_lifecycle_action(bridge, deployment_id, "stop")
    stopped = wait_status_retry(bridge, deployment_id, {"STOPPED"}, timeout=360)
    if not bool((stopped.get("storage") or {}).get("gpu_released")):
        raise AcceptanceError("stopped instance did not release its GPU")
    control = control_state(active_ids)
    if any(claim["instance_id"] == deployment_id for claim in control["claims"]):
        raise AcceptanceError("stopped instance retained its GPU claim")
    after_stop_health = all_fleet_health()
    assert_unrelated_containers(
        before_health,
        after_stop_health,
        active_ids,
        mappings,
        deployment_id,
    )
    if miner_for_gpu(released_uuid) not in after_stop_health[target_mapping["host_id"]]["miners"]:
        raise AcceptanceError("released GPU did not return to Pearl mining")
    for miner_name, container_id in before_health[target_mapping["host_id"]]["miners"].items():
        if after_stop_health[target_mapping["host_id"]]["miners"].get(miner_name) != container_id:
            raise AcceptanceError("stop changed an unrelated mining container")
    stopped_billing = billing_summary(bridge)
    target_open = [
        item
        for item in stopped_billing.get("usage") or []
        if item.get("deployment_id") == deployment_id and item.get("open")
    ]
    charge_kinds = {str(item.get("charge_kind")) for item in target_open}
    if "COMPUTE_RUNNING" in charge_kinds or "STOPPED_STORAGE" not in charge_kinds:
        raise AcceptanceError("stopped billing did not switch to storage-only")
    storage_only_rate = float(stopped.get("current_hourly_estimate_usd") or 0)
    expected_stopped_rate = (
        sum(
            rate_by_id[instance_id]
            for instance_id in active_ids
            if instance_id != deployment_id
        )
        + storage_only_rate
    )
    if abs(float(stopped_billing.get("current_spending_rate_usd") or 0) - expected_stopped_rate) > 0.00001:
        raise AcceptanceError("stopped instance retained GPU billing")
    verify_workspace_file(bridge, deployment_id, file_path, marker)
    request_lifecycle_action(bridge, deployment_id, "start")
    ready = wait_status_retry(bridge, deployment_id, {"READY"}, timeout=600)
    after_start_health = all_fleet_health()
    assert_unrelated_containers(
        before_health,
        after_start_health,
        active_ids,
        mappings,
        deployment_id,
    )
    current_mappings = mapping_for(active_ids)["mappings"]
    if current_mappings[deployment_id]["host_id"] != target_mapping["host_id"]:
        raise AcceptanceError("restarted instance moved to a different physical host")
    reallocated_uuid = current_mappings[deployment_id]["gpu_uuids"][0]
    reallocated_miner = miner_for_gpu(reallocated_uuid)
    if reallocated_miner not in after_stop_health[target_mapping["host_id"]]["miners"]:
        raise AcceptanceError("restarted instance received a GPU that was not free")
    restarted_billing = billing_summary(bridge)
    if abs(float(restarted_billing.get("current_spending_rate_usd") or 0) - sum(rate_by_id.values())) > 0.00001:
        raise AcceptanceError("start did not resume the exact GPU hourly rate")
    expected_after_start_miners = {
        name: container_id
        for name, container_id in after_stop_health[target_mapping["host_id"]]["miners"].items()
        if name != reallocated_miner
    }
    if after_start_health[target_mapping["host_id"]]["miners"] != expected_after_start_miners:
        raise AcceptanceError("start changed an unrelated mining container")
    verify_workspace_file(bridge, deployment_id, file_path, marker)
    verify_ssh_file(key, known_hosts, ready, file_path, marker)
    return {
        "instance_id": deployment_id,
        "host_id": target_mapping["host_id"],
        "gpu_uuid": released_uuid,
        "reallocated_gpu_uuid": reallocated_uuid,
        "same_gpu_reallocated": reallocated_uuid == released_uuid,
        "stopped_status": stopped["status"],
        "restarted_status": ready["status"],
        "miner_during_stop": miner_for_gpu(released_uuid),
        "storage_only_hourly_usd": storage_only_rate,
        "unrelated_containers_unchanged": True,
        "file_persisted_sha256": hashlib.sha256(marker).hexdigest(),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--bridge", default="http://127.0.0.1:9333")
    parser.add_argument(
        "--token-file", type=Path, default=Path("/tmp/phase14-bridge-token")
    )
    parser.add_argument("--reserve-balance-usd", type=float, default=1.0)
    args = parser.parse_args()
    bridge = Bridge(args.bridge, args.token_file)
    temporary = Path(tempfile.mkdtemp(prefix="phase14-lifecycle-"))
    os.chmod(temporary, 0o700)
    evidence: dict[str, Any] = {
        "phase": "14-lifecycle-acceptance",
        "started_at": int(time.time()),
        "credentials_recorded": False,
        "passed": False,
        "cleanup": {},
    }
    created: list[str] = []
    key_id = ""

    def record() -> None:
        evidence["updated_at"] = int(time.time())
        write_evidence(args.output, evidence)

    try:
        status, session, _ = bridge.call("GET", "/api/v1/auth/session", timeout=45)
        if status != 200 or not session.get("authenticated"):
            raise AcceptanceError("owner session is not authenticated")
        owner_user_id = str(session["user"]["id"])
        opening_billing = billing_summary(bridge)
        opening_balance = float(opening_billing["paid_balance_usd"])
        if opening_balance < args.reserve_balance_usd + 1.0:
            raise AcceptanceError("paid balance is insufficient for lifecycle acceptance")
        opening_finance = financial_database_state([], owner_user_id)
        pre_state = control_state()
        if pre_state["active_instances"] != 0 or pre_state["claims"]:
            raise AcceptanceError("lifecycle acceptance requires a clean fleet")
        pre_health = all_fleet_health()
        if any(len(pre_health[host]["miners"]) != count for host, count in {"rig1": 4, "rig2": 5, "rig3": 6, "rig4": 5}.items()):
            raise AcceptanceError("lifecycle acceptance requires 20 active miners")
        baseline_miners = {
            host: dict(data["miners"]) for host, data in pre_health.items()
        }
        evidence["opening"] = {
            "paid_balance_usd": opening_billing["paid_balance_usd"],
            "paid_balance_units": int(opening_finance["owner_ledger_net_units"]),
            "baseline_miners": baseline_miners,
        }
        key_path, key_record = register_ssh_key(bridge, temporary)
        key_id = str(key_record["id"])
        offers = current_offers(bridge)
        deployed: dict[str, dict[str, Any]] = {}
        for spec in SPECS:
            offer = offer_for(spec, current_offers(bridge))
            result = deploy_spec(bridge, spec, offer, key_id)
            deployed[spec["key"]] = {**spec, **result}
            created.append(result["deployment_id"])
        evidence["deployments"] = list(deployed.values())
        record()

        ids = [deployed[key]["deployment_id"] for key in SELECTED_KEYS]
        by_key = {key: deployed[key]["deployment_id"] for key in SELECTED_KEYS}
        statuses: dict[str, dict[str, Any]] = {}
        deadline = time.monotonic() + 900
        while time.monotonic() < deadline:
            statuses = {instance_id: get_instance(bridge, instance_id) for instance_id in ids}
            if any(item.get("status") == "FAILED" for item in statuses.values()):
                raise AcceptanceError("a lifecycle instance entered FAILED")
            if all(item.get("status") == "READY" for item in statuses.values()):
                break
            time.sleep(3)
        else:
            raise TimeoutError("lifecycle instances did not all reach READY")
        first_ready = next(iter(statuses.values()))
        known_hosts = temporary / "known_hosts"
        evidence["public_ssh_host_key"] = scan_public_ssh_host(first_ready, known_hosts)
        mapping_result = mapping_for(ids)
        mappings = mapping_result["mappings"]
        if len({item["gpu_uuids"][0] for item in mappings.values()}) != len(ids):
            raise AcceptanceError("lifecycle instances received duplicate GPUs")
        during_health = all_fleet_health()
        rate_by_id = {
            item["deployment_id"]: float(item["expected_hourly_usd"])
            for item in deployed.values()
        }
        expected_total_rate = sum(rate_by_id.values())
        ready_billing = billing_summary(bridge)
        if abs(float(ready_billing.get("current_spending_rate_usd") or 0) - expected_total_rate) > 0.00001:
            raise AcceptanceError("lifecycle billing rate differs from the exact quotes")
        evidence["pricing"] = {
            "expected_hourly_usd": round(expected_total_rate, 8),
            "observed_hourly_usd": ready_billing.get("current_spending_rate_usd"),
        }
        touched_uuids = {item["gpu_uuids"][0] for item in mappings.values()}
        for host in baseline_miners:
            expected = {
                name: container_id
                for name, container_id in baseline_miners[host].items()
                if not any(
                    name.endswith(gpu_uuid.removeprefix("GPU-")[:8])
                    for gpu_uuid in touched_uuids
                )
            }
            if during_health[host]["miners"] != expected:
                raise AcceptanceError(
                    f"{host} did not preserve every unallocated miner container"
                )
        evidence["initial_mapping"] = mappings

        markers: dict[str, bytes] = {}
        file_paths: dict[str, str] = {}
        for instance_id in ids:
            marker = secrets.token_bytes(65536)
            path = f"/phase14-lifecycle-{instance_id[-8:]}.bin"
            csrf = bridge.open_files_session(instance_id)
            bridge.upload_file(instance_id, csrf, path, marker)
            wait_file_bytes(bridge, instance_id, csrf, path, marker)
            markers[instance_id] = marker
            file_paths[instance_id] = path
            verify_ssh_file(key_path, known_hosts, statuses[instance_id], path, marker)
        evidence["workspace_files_verified"] = {
            instance_id: hashlib.sha256(marker).hexdigest()
            for instance_id, marker in markers.items()
        }

        lifecycle_results: list[dict[str, Any]] = []
        rig2_a, rig2_b = by_key["r2-01"], by_key["r2-02"]
        # Prove same-host independence first: stop A while B remains live.
        for key in ("r2-01", "r1-01", "r3-01", "r4-01"):
            result = stop_start_instance(
                bridge,
                key_path,
                known_hosts,
                by_key[key],
                markers[by_key[key]],
                file_paths[by_key[key]],
                ids,
                mappings,
                rate_by_id,
            )
            lifecycle_results.append(result)
            touched_uuids.add(str(result["reallocated_gpu_uuid"]))
            mappings = mapping_for(ids)["mappings"]
            evidence["current_mapping"] = mappings
            record()

        # Exercise the dedicated Restart workflow on the sibling Rig 2 tenant.
        before_restart_mappings = mapping_for(ids)["mappings"]
        before_restart_health = all_fleet_health()
        before_restart_ids = {
            item["name"]: item["id"]
            for data in before_restart_health.values()
            for item in data["customer_containers"]
        }
        request_restart(bridge, rig2_b)
        restart_deadline = time.monotonic() + 600
        saw_transition = False
        restarted: dict[str, Any] = {}
        while time.monotonic() < restart_deadline:
            restarted = get_instance(bridge, rig2_b)
            current = str(restarted.get("status") or "")
            if current != "READY":
                saw_transition = True
            if saw_transition and current == "READY":
                break
            if current in {"FAILED", "TERMINATED"}:
                raise AcceptanceError("restart entered a terminal failure")
            time.sleep(1)
        else:
            raise TimeoutError("restart did not complete")
        after_restart_health = all_fleet_health()
        assert_unrelated_containers(
            before_restart_health,
            after_restart_health,
            ids,
            before_restart_mappings,
            rig2_b,
        )
        after_restart_mappings = mapping_for(ids)["mappings"]
        if after_restart_mappings[rig2_b]["host_id"] != before_restart_mappings[rig2_b]["host_id"]:
            raise AcceptanceError("restart moved the instance to a different host")
        old_restart_uuid = before_restart_mappings[rig2_b]["gpu_uuids"][0]
        restarted_uuid = after_restart_mappings[rig2_b]["gpu_uuids"][0]
        if (
            restarted_uuid != old_restart_uuid
            and miner_for_gpu(restarted_uuid) not in before_restart_health["rig2"]["miners"]
        ):
            raise AcceptanceError("restart used a GPU that was not free")
        before_restart_miners = before_restart_health["rig2"]["miners"]
        after_restart_miners = after_restart_health["rig2"]["miners"]
        if restarted_uuid == old_restart_uuid:
            expected_names = set(before_restart_miners)
        else:
            expected_names = (
                set(before_restart_miners)
                - {miner_for_gpu(restarted_uuid)}
            ) | {miner_for_gpu(old_restart_uuid)}
        if set(after_restart_miners) != expected_names:
            raise AcceptanceError("restart changed the Rig 2 miner topology")
        for miner_name, container_id in before_restart_miners.items():
            if (
                restarted_uuid != old_restart_uuid
                and miner_name == miner_for_gpu(restarted_uuid)
            ):
                continue
            if after_restart_miners.get(miner_name) != container_id:
                raise AcceptanceError("restart changed an unrelated mining container")
        touched_uuids.add(restarted_uuid)
        mappings = after_restart_mappings
        verify_workspace_file(bridge, rig2_b, file_paths[rig2_b], markers[rig2_b])
        verify_ssh_file(key_path, known_hosts, restarted, file_paths[rig2_b], markers[rig2_b])
        evidence["lifecycle"] = {
            "stop_start": lifecycle_results,
            "restart": {
                "instance_id": rig2_b,
                "status": restarted["status"],
                "reallocated_gpu_uuid": restarted_uuid,
                "same_gpu_uuid": restarted_uuid == old_restart_uuid,
                "file_persisted": True,
                "unrelated_containers_unchanged": True,
            },
        }
        record()

        # Terminate one sibling on Rig 2 while the other remains live.
        current_mappings = mapping_for(ids)["mappings"]
        released_uuid = current_mappings[rig2_a]["gpu_uuids"][0]
        before_term_health = all_fleet_health()
        terminated_a = terminate_instance(bridge, rig2_a)
        created.remove(rig2_a)
        ids.remove(rig2_a)
        after_term_health = all_fleet_health()
        assert_unrelated_containers(
            before_term_health,
            after_term_health,
            ids + [rig2_a],
            current_mappings,
            rig2_a,
        )
        if miner_for_gpu(released_uuid) not in after_term_health["rig2"]["miners"]:
            raise AcceptanceError("terminated GPU did not return to mining")
        for miner_name, container_id in before_term_health["rig2"]["miners"].items():
            if after_term_health["rig2"]["miners"].get(miner_name) != container_id:
                raise AcceptanceError("termination changed an unrelated Rig 2 miner")
        verify_workspace_file(bridge, rig2_b, file_paths[rig2_b], markers[rig2_b])
        verify_ssh_file(key_path, known_hosts, get_instance(bridge, rig2_b), file_paths[rig2_b], markers[rig2_b])
        old_files_status, _, _ = bridge.call(
            "GET",
            f"/w/{urllib.parse.quote(rig2_a)}/files/api/session",
            timeout=30,
        )
        if old_files_status not in {401, 403, 404}:
            raise AcceptanceError("terminated instance retained File Manager access")
        evidence["termination_independence"] = {
            "terminated": rig2_a,
            "status": terminated_a["status"],
            "released_gpu_uuid": released_uuid,
            "sibling_instance": rig2_b,
            "sibling_file_and_ssh_verified": True,
            "old_files_http": old_files_status,
        }

        terminate_many(bridge, list(ids))
        for instance_id in list(ids):
            created.remove(instance_id)
        ids.clear()
        evidence["terminated"] = len(SELECTED_KEYS)

        # Wait for accounting closure and all independent miners.
        deadline = time.monotonic() + 300
        while time.monotonic() < deadline:
            final_billing = billing_summary(bridge)
            if (
                int(final_billing.get("billable_reservation_count") or 0) == 0
                and float(final_billing.get("open_usage_usd") or 0) == 0
            ):
                break
            time.sleep(2)
        else:
            raise AcceptanceError("billing did not close after lifecycle terminations")
        restored: dict[str, Any] = {}
        deadline = time.monotonic() + 180
        while time.monotonic() < deadline:
            restored = all_fleet_health()
            if all(
                len(restored[host]["miners"]) == count
                for host, count in {"rig1": 4, "rig2": 5, "rig3": 6, "rig4": 5}.items()
            ):
                break
            time.sleep(2)
        else:
            raise AcceptanceError("all 20 miners did not return")
        control = control_state()
        if control["active_instances"] != 0 or control["claims"]:
            raise AcceptanceError("lifecycle cleanup left active resources")

        # Unallocated miner IDs must be unchanged; allocated GPUs must have new
        # mining containers created only after their termination.
        current_miners = {
            host: dict(data["miners"]) for host, data in restored.items()
        }
        untouched_baseline = {
            host: {
                name: container_id
                for name, container_id in baseline_miners[host].items()
                if not any(
                    name.endswith(gpu_uuid.removeprefix("GPU-")[:8])
                    for gpu_uuid in touched_uuids
                )
            }
            for host in baseline_miners
        }
        for host in baseline_miners:
            for name, container_id in untouched_baseline[host].items():
                if current_miners[host].get(name) != container_id:
                    raise AcceptanceError("an unallocated miner container ID changed")
        gpu_host_by_uuid = {
            str(item["gpu_uuid"]): str(item["host_id"])
            for item in control["gpus"]
        }
        for gpu_uuid in touched_uuids:
            miner_name = miner_for_gpu(gpu_uuid)
            host = gpu_host_by_uuid[gpu_uuid]
            if current_miners[host][miner_name] in {
                value for host_map in baseline_miners.values() for value in host_map.values()
            }:
                raise AcceptanceError("released GPU did not receive a fresh miner container")

        accepted_before = {
            item["uuid"]: int(item["accepted"])
            for data in restored.values()
            for item in data.get("monitor_gpus") or []
        }
        if len(accepted_before) != 20:
            raise AcceptanceError("20 accepted-share monitors were not available")
        restore_started = time.monotonic()
        samples: list[dict[str, Any]] = []
        while True:
            elapsed = time.monotonic() - restore_started
            health = all_fleet_health()
            control = control_state()
            if control["active_instances"] != 0 or control["claims"]:
                raise AcceptanceError("orphan resource appeared during restoration")
            if any(len(health[host]["miners"]) != count for host, count in {"rig1": 4, "rig2": 5, "rig3": 6, "rig4": 5}.items()):
                raise AcceptanceError("miners dropped during restoration")
            xids = sum(int(data["xid_count"]) for data in health.values())
            if xids:
                raise AcceptanceError("Xid recorded during restoration")
            limits = {
                float(gpu["power_limit"])
                for data in health.values()
                for gpu in data["gpus"]
            }
            if limits != {320.0}:
                raise AcceptanceError("power limit changed during restoration")
            accepted = {
                item["uuid"]: int(item["accepted"])
                for data in health.values()
                for item in data.get("monitor_gpus") or []
            }
            samples.append(
                {
                    "elapsed_s": round(elapsed, 1),
                    "miners": sum(len(data["miners"]) for data in health.values()),
                    "accepted": accepted,
                    "xid_events": xids,
                    "power_limits": sorted(limits),
                    "max_temperature_c": max(float(gpu["temperature"]) for data in health.values() for gpu in data["gpus"]),
                }
            )
            if elapsed >= 600:
                break
            time.sleep(min(60, max(1, 600 - elapsed)))
        accepted_after = samples[-1]["accepted"]
        deltas = {
            uuid: accepted_after[uuid] - accepted_before[uuid]
            for uuid in accepted_before
        }
        if any(delta <= 0 for delta in deltas.values()):
            raise AcceptanceError("accepted shares did not increase on every GPU")
        evidence["mining_restoration"] = {
            "minutes": 10,
            "miner_containers": 20,
            "untouched_miner_ids_unchanged": 20 - len(touched_uuids),
            "released_gpu_miners_recreated": len(touched_uuids),
            "touched_gpu_uuids": sorted(touched_uuids),
            "accepted_share_deltas": deltas,
            "xid_events": 0,
            "all_power_limits_w": 320.0,
            "samples": samples,
        }

        time.sleep(15)
        repeated_billing = billing_summary(bridge)
        if (
            repeated_billing["paid_balance_usd"] != final_billing["paid_balance_usd"]
            or repeated_billing["open_usage_usd"] != final_billing["open_usage_usd"]
        ):
            raise AcceptanceError("idle billing was not idempotent")
        finance = financial_database_state(
            [item["deployment_id"] for item in deployed.values()], owner_user_id
        )
        if any(item["stopped_at"] is None for item in finance["snapshots"]):
            raise AcceptanceError("a lifecycle usage snapshot remained open")
        if any(not item["billed"] for item in finance["snapshots"]):
            raise AcceptanceError("a lifecycle usage snapshot remained unbilled")
        if finance["counts"] != opening_finance["counts"]:
            raise AcceptanceError("payment or invoice counts changed")
        snapshot_cost_units = sum(int(item["cost_units"]) for item in finance["snapshots"])
        final_units = int(finance["owner_ledger_net_units"])
        opening_units = int(opening_finance["owner_ledger_net_units"])
        if opening_units - snapshot_cost_units != final_units:
            raise AcceptanceError("lifecycle wallet does not reconcile to usage snapshots")
        if int(finance["snapshot_ledger_net_units"]) != -snapshot_cost_units:
            raise AcceptanceError("lifecycle ledger charges do not equal snapshots")
        if int(finance["snapshot_ledger_entry_count"]) != int(finance["snapshot_ledger_unique_idempotency_keys"]):
            raise AcceptanceError("duplicate lifecycle ledger idempotency key")
        meter_by_id = {
            item["usage_interval_id"]: item for item in finance["meters"]
        }
        for snapshot in finance["snapshots"]:
            expected = int(snapshot["cost_units"])
            meter = meter_by_id.get(snapshot["usage_interval_id"])
            if expected and (
                meter is None
                or int(meter["charged_units"]) != expected
                or int(meter["last_cost_units"]) != expected
            ):
                raise AcceptanceError("lifecycle usage meter mismatch")
        final_balance = float(repeated_billing["paid_balance_usd"])
        if final_balance < args.reserve_balance_usd:
            raise AcceptanceError("mandatory paid-balance reserve was crossed")
        evidence["financial"] = {
            "opening_paid_balance_usd": opening_balance,
            "final_paid_balance_usd": final_balance,
            "run_spend_usd": round(opening_balance - final_balance, 8),
            "usage_snapshot_count": len(finance["snapshots"]),
            "usage_snapshot_cost_units": snapshot_cost_units,
            "usage_snapshot_cost_usd": round(snapshot_cost_units / 100_000_000, 8),
            "ledger_idempotency_keys_unique": True,
            "payment_and_invoice_counts_unchanged": True,
            "open_usage_usd": repeated_billing["open_usage_usd"],
            "reserve_balance_usd": args.reserve_balance_usd,
        }
        evidence["final_control_state"] = control
        evidence["passed"] = True
        print(
            f"LIFECYCLE_ACCEPTANCE_PASSED spend={opening_balance - final_balance:.8f} "
            f"balance={final_balance:.8f}",
            flush=True,
        )
        record()
        return 0
    finally:
        # Keep cleanup explicit and idempotent even on an acceptance failure.
        try:
            if created:
                try:
                    cleanup = terminate_many(bridge, list(created), timeout=900, allow_failed=True)
                    evidence["cleanup"].update(
                        {
                            key: str(value.get("status") or "TERMINATED")
                            for key, value in cleanup.items()
                        }
                    )
                except Exception as cleanup_error:
                    evidence["cleanup"]["termination"] = type(cleanup_error).__name__
            try:
                cleanup_control = control_state()
                evidence["cleanup"]["control_state"] = (
                    "clean"
                    if cleanup_control["active_instances"] == 0
                    and not cleanup_control["claims"]
                    else "not_clean"
                )
            except Exception as cleanup_error:
                evidence["cleanup"]["control_state"] = type(cleanup_error).__name__
            if key_id:
                try:
                    revoke_ssh_key(bridge, key_id)
                    evidence["cleanup"]["ssh_key"] = "revoked"
                except Exception as cleanup_error:
                    evidence["cleanup"]["ssh_key"] = type(cleanup_error).__name__
        finally:
            evidence["finished_at"] = int(time.time())
            record()
            shutil.rmtree(temporary, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
