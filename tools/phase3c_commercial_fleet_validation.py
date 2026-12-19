#!/usr/bin/env python3
"""Validate maximum public commercial configurations on every physical host."""

from __future__ import annotations

import argparse
import hashlib
import json
import secrets
import sys
import time
import urllib.parse
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.phase3c_live_validation import (  # noqa: E402
    Account,
    configuration,
    quote,
    terminate,
    wait_for_status,
)


SCENARIOS = (
    {
        "name": "rig1-mixed-four",
        "model": "Mixed NVIDIA GPUs",
        "pricing_mode": "mixed_rates",
        "location": "Bistrița, Romania",
        "gpu_count": 4,
        "storage_gb": 80,
        "running_hourly_usd": 0.78,
        "stopped_hourly_usd": 0.00333333,
        "adaptive": True,
    },
    {
        "name": "rig2-five-4090",
        "model": "NVIDIA GeForce RTX 4090",
        "pricing_mode": "single_model",
        "location": "Bistrița, Romania",
        "gpu_count": 5,
        "storage_gb": 100,
        "running_hourly_usd": 1.75,
        "stopped_hourly_usd": 0.00416667,
        "adaptive": True,
    },
    {
        "name": "rig3-six-5080",
        "model": "NVIDIA GeForce RTX 5080",
        "pricing_mode": "single_model",
        "location": "Bistrița, Romania",
        "gpu_count": 6,
        "storage_gb": 120,
        "running_hourly_usd": 1.62,
        "stopped_hourly_usd": 0.005,
        "adaptive": True,
    },
    {
        "name": "rig4-five-5080",
        "model": "NVIDIA GeForce RTX 5080",
        "pricing_mode": "single_model",
        "location": "Năsăud, Romania",
        "gpu_count": 5,
        "storage_gb": 100,
        "running_hourly_usd": 1.35,
        "stopped_hourly_usd": 0.00416667,
        "adaptive": False,
    },
)


def offers(account: Account) -> list[dict[str, Any]]:
    status, payload, _ = account.request("GET", "/api/v1/public/offers")
    if status != 200:
        raise RuntimeError("public offers unavailable")
    return list(payload.get("offers") or [])


def find_offer(
    account: Account,
    scenario: dict[str, Any],
    *,
    require_available: bool = True,
) -> dict[str, Any]:
    offer = next(
        (
            item
            for item in offers(account)
            if item.get("model") == scenario["model"]
            and item.get("location") == scenario["location"]
            and item.get("pricing_mode") == scenario["pricing_mode"]
        ),
        None,
    )
    if offer is None:
        raise RuntimeError(f"{scenario['name']} offer is missing from the public catalog")
    if require_available:
        if int(offer.get("max_gpu_count") or 0) < int(scenario["gpu_count"]):
            raise RuntimeError(f"{scenario['name']} maximum GPU count is too low")
        if int(offer.get("available_count") or 0) < int(
            scenario["gpu_count"]
        ):
            raise RuntimeError(f"{scenario['name']} does not have all GPUs available")
    return offer


def deploy_full(
    account: Account,
    name: str,
    offer_id: str,
    scenario: dict[str, Any],
    priced: dict[str, Any],
) -> str:
    resources = priced["configuration"]
    status, payload = account.dashboard_write(
        "POST",
        "/api/v1/instances",
        {
            "name": name,
            "offer_id": offer_id,
            "template_id": "ubuntu-cuda",
            "gpu_count": scenario["gpu_count"],
            "storage_gb": scenario["storage_gb"],
            "vcpus": resources["vcpus"],
            "memory_mb": resources["memory_mb"],
            "expected_vcpus": resources["vcpus"],
            "expected_memory_mb": resources["memory_mb"],
            "ssh_key_id": "",
            "expected_pricing_version": priced["pricing_version"],
            "expected_policy_version": priced["policy_version"],
            "expected_hourly_usd": priced["totals"]["per_hour_usd"],
            "env": {},
        },
        idempotency_key="phase3c-fleet-" + secrets.token_hex(12),
    )
    if status not in {200, 202}:
        raise RuntimeError(
            f"{scenario['name']} deployment failed: HTTP {status} "
            f"{payload.get('error')}"
        )
    return str(payload["id"])


def wait_offer_available(
    account: Account,
    scenario: dict[str, Any],
    *,
    expected: int,
    timeout: float = 90,
) -> dict[str, Any]:
    deadline = time.monotonic() + timeout
    last = None
    while time.monotonic() < deadline:
        last = find_offer(account, scenario, require_available=False)
        if int(last.get("available_count") or 0) == expected:
            if expected > 0 and int(last.get("max_gpu_count") or 0) < expected:
                raise RuntimeError(
                    f"{scenario['name']} returned {expected} available GPUs "
                    "without advertising that count"
                )
            return last
        time.sleep(2)
    raise RuntimeError(
        f"{scenario['name']} offer availability did not become {expected}; "
        f"last={last and last.get('available_count')}"
    )


def billing_summary(account: Account) -> dict[str, Any]:
    status, payload, _ = account.request("GET", "/api/v1/billing/summary")
    if status != 200:
        raise RuntimeError("billing summary unavailable")
    return payload


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--accounts", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.accounts.stat().st_mode & 0o077:
        raise SystemExit("accounts file must be mode 0600")
    raw = json.loads(args.accounts.read_text(encoding="utf-8"))
    item = raw["accounts"][0]
    account = Account(item["email"], item["password"], item["label"])
    account.login()
    evidence: dict[str, Any] = {
        "phase": "3C-commercial-fleet",
        "started_at": int(time.time()),
        "credentials_recorded": False,
        "scenarios": [],
    }
    deployment = ""
    current_scenario: dict[str, Any] | None = None
    try:
        # Validate the three hosts not performing an independent cache sync
        # first; Rig 1's background DeepSeek sync can finish concurrently.
        for scenario in sorted(
            SCENARIOS,
            key=lambda item: 1 if item["name"] == "rig1-mixed-four" else 0,
        ):
            current_scenario = scenario
            offer = find_offer(account, scenario)
            if offer.get("supported_gpu_counts") != list(
                range(1, int(scenario["gpu_count"]) + 1)
            ):
                raise RuntimeError(
                    f"{scenario['name']} did not advertise every count 1..N"
                )
            constraints = configuration(
                account,
                offer["id"],
                "ubuntu-cuda",
                int(scenario["gpu_count"]),
            )
            limits = constraints["limits"]
            priced = quote(
                account,
                offer["id"],
                "ubuntu-cuda",
                int(scenario["gpu_count"]),
                int(scenario["storage_gb"]),
            )
            config = priced["configuration"]
            expected_cpu = int(limits["recommended_vcpus_per_gpu"]) * int(
                scenario["gpu_count"]
            )
            expected_memory = (
                int(limits["recommended_memory_gib_per_gpu"])
                * int(scenario["gpu_count"])
                * 1024
            )
            if int(config["vcpus"]) != expected_cpu or int(
                config["memory_mb"]
            ) != expected_memory:
                raise RuntimeError(f"{scenario['name']} quote ignored adaptive limits")
            if bool(config.get("adaptive_package")) != bool(scenario["adaptive"]):
                raise RuntimeError(f"{scenario['name']} adaptive flag mismatch")
            running_rate = float(priced["totals"]["per_hour_usd"])
            stopped_rate = float(priced["stopped_totals"]["per_hour_usd"])
            if abs(running_rate - float(scenario["running_hourly_usd"])) > 1e-8:
                raise RuntimeError(f"{scenario['name']} running rate mismatch")
            if abs(stopped_rate - float(scenario["stopped_hourly_usd"])) > 1e-8:
                raise RuntimeError(f"{scenario['name']} stopped rate mismatch")
            if abs(float(priced["totals"]["per_24h_usd"]) - running_rate * 24) > 1e-6:
                raise RuntimeError(f"{scenario['name']} daily rate mismatch")
            if abs(float(priced["totals"]["per_30d_usd"]) - running_rate * 720) > 1e-4:
                raise RuntimeError(f"{scenario['name']} 30-day rate mismatch")

            deployment = deploy_full(
                account,
                f"phase3c-{scenario['name']}",
                offer["id"],
                scenario,
                priced,
            )
            ready = wait_for_status(account, deployment, {"READY"}, timeout=360)
            if int(ready["gpu"]["count"]) != int(scenario["gpu_count"]):
                raise RuntimeError(f"{scenario['name']} GPU count mismatch")
            if int(ready["resources"]["vcpus"]) != expected_cpu or int(
                ready["resources"]["memory_mb"]
            ) != expected_memory:
                raise RuntimeError(f"{scenario['name']} deployment resource mismatch")
            unavailable = wait_offer_available(
                account, scenario, expected=0
            )
            if unavailable.get("availability") != "RESERVED":
                raise RuntimeError(f"{scenario['name']} full offer was not reserved")
            running_billing = billing_summary(account)
            running_billed = float(running_billing["current_spending_rate_usd"])
            if abs(running_billed - running_rate) > 1e-6:
                raise RuntimeError(f"{scenario['name']} running billing mismatch")

            status, _ = account.dashboard_write(
                "POST",
                f"/api/v1/instances/{urllib.parse.quote(deployment)}/stop",
                {},
            )
            if status not in {200, 202}:
                raise RuntimeError(f"{scenario['name']} stop failed")
            stopped = wait_for_status(account, deployment, {"STOPPED"})
            if not stopped["storage"]["gpu_released"]:
                raise RuntimeError(f"{scenario['name']} stop did not release GPU")
            wait_offer_available(
                account,
                scenario,
                expected=int(scenario["gpu_count"]),
            )
            stopped_billing = billing_summary(account)
            stopped_billed = float(stopped_billing["current_spending_rate_usd"])
            if abs(stopped_billed - stopped_rate) > 1e-6:
                raise RuntimeError(f"{scenario['name']} stopped billing mismatch")
            open_kinds = {
                row["charge_kind"]
                for row in stopped_billing.get("usage", [])
                if row.get("deployment_id") == deployment and row.get("open")
            }
            if open_kinds != {"STOPPED_STORAGE"}:
                raise RuntimeError(
                    f"{scenario['name']} stopped charge kinds were {open_kinds}"
                )

            csrf = account.open_files_session(deployment)
            content = (
                f"Coresome {scenario['name']} retained workspace\n".encode()
                + secrets.token_bytes(4096)
            )
            digest = hashlib.sha256(content).hexdigest()
            filename = f"/phase3c-{scenario['name']}-retained.bin"
            account.upload_file(deployment, csrf, filename, content)
            status, _, downloaded = account.files_request(
                deployment,
                csrf,
                "GET",
                "download?path=" + urllib.parse.quote(filename, safe=""),
            )
            if status != 200 or hashlib.sha256(downloaded).hexdigest() != digest:
                raise RuntimeError(f"{scenario['name']} stopped file checksum failed")

            status, _ = account.dashboard_write(
                "POST",
                f"/api/v1/instances/{urllib.parse.quote(deployment)}/start",
                {},
            )
            if status not in {200, 202}:
                raise RuntimeError(f"{scenario['name']} start failed")
            restarted = wait_for_status(account, deployment, {"READY"}, timeout=360)
            if int(restarted["resources"]["storage_gb"]) != int(
                scenario["storage_gb"]
            ):
                raise RuntimeError(f"{scenario['name']} storage changed on restart")
            csrf_restarted = account.open_files_session(deployment)
            status, _, after_restart = account.files_request(
                deployment,
                csrf_restarted,
                "GET",
                "download?path=" + urllib.parse.quote(filename, safe=""),
            )
            if (
                status != 200
                or hashlib.sha256(after_restart).hexdigest() != digest
            ):
                raise RuntimeError(f"{scenario['name']} restart file checksum failed")
            restart_billing = billing_summary(account)
            if abs(
                float(restart_billing["current_spending_rate_usd"]) - running_rate
            ) > 1e-6:
                raise RuntimeError(f"{scenario['name']} restart billing mismatch")

            terminated = terminate(account, deployment)
            deployment = ""
            wait_offer_available(
                account,
                scenario,
                expected=int(scenario["gpu_count"]),
            )
            evidence["scenarios"].append(
                {
                    "name": scenario["name"],
                    "gpu_count": scenario["gpu_count"],
                    "offer_id": offer["id"],
                    "model": offer["model"],
                    "location": offer["location"],
                    "supported_gpu_counts": offer["supported_gpu_counts"],
                    "vcpus": expected_cpu,
                    "memory_mb": expected_memory,
                    "storage_gb": scenario["storage_gb"],
                    "running_hourly_usd": running_rate,
                    "stopped_hourly_usd": stopped_rate,
                    "running_billed_rate_usd": running_billed,
                    "stopped_billed_rate_usd": stopped_billed,
                    "stopped_open_charge_kinds": sorted(open_kinds),
                    "retained_file_sha256": digest,
                    "stopped_file_download_matches": True,
                    "restart_file_download_matches": True,
                    "terminated_status": terminated["status"],
                    "offer_returned_to_pool": True,
                }
            )
        evidence["passed"] = True
    finally:
        if deployment:
            try:
                evidence["cleanup"] = terminate(account, deployment)["status"]
            except Exception as error:
                evidence["cleanup"] = f"cleanup_error:{type(error).__name__}"
        evidence["finished_at"] = int(time.time())
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(
            json.dumps(evidence, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
    print(
        json.dumps(
            {
                "passed": evidence.get("passed", False),
                "scenarios": len(evidence["scenarios"]),
                "output": str(args.output),
            },
            sort_keys=True,
        )
    )
    return 0 if evidence.get("passed") else 1


if __name__ == "__main__":
    raise SystemExit(main())
