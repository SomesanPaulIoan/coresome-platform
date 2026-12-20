#!/usr/bin/env python3
"""Synthetic 70-GPU control-plane and commercial API load test.

This measures simulated capacity only. It does not allocate real GPUs and must
not be described as hardware qualification.
"""

from __future__ import annotations

import argparse
import concurrent.futures
import json
import os
import secrets
import statistics
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from commercial.server import CommercialHTTPServer, Handler
from commercial.service import CommercialService, ServiceError
from coresome.core import Orchestrator
from coresome.database import Database
from coresome.scheduler import NoCapacityError


SSH_KEY = (
    "ssh-ed25519 "
    "AAAAC3NzaC1lZDI1NTE5AAAAISyntheticLoadTestKeyOnly load@coresome.invalid"
)
HOST_SPECS = [
    ("rig1", "Bistrița, Romania", [("NVIDIA GeForce RTX 4080", 6), ("NVIDIA GeForce RTX 4080 SUPER", 12)]),
    ("rig2", "Bistrița, Romania", [("NVIDIA GeForce RTX 4090", 17)]),
    ("rig3", "Bistrița, Romania", [("NVIDIA GeForce RTX 5080", 18)]),
    ("rig4", "Năsăud, Romania", [("NVIDIA GeForce RTX 5080", 17)]),
]


def percentile(values: list[float], fraction: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    index = min(len(ordered) - 1, max(0, int(round((len(ordered) - 1) * fraction))))
    return round(ordered[index], 3)


def latency_summary(values: list[float]) -> dict[str, float]:
    return {
        "count": len(values),
        "p50_ms": percentile(values, 0.50),
        "p95_ms": percentile(values, 0.95),
        "p99_ms": percentile(values, 0.99),
        "max_ms": round(max(values), 3) if values else 0.0,
        "mean_ms": round(statistics.fmean(values), 3) if values else 0.0,
    }


def build_synthetic_fleet(database: Database, config: dict[str, Any]) -> Orchestrator:
    core = Orchestrator(database, config)
    for host_index, (host_id, location, model_counts) in enumerate(HOST_SPECS, 1):
        token, _ = core.create_enrollment_token(host_id, host_id, location)
        fingerprint = hashlib_fingerprint(host_id)
        core.complete_enrollment(
            host_id=host_id,
            token=token,
            cert_fingerprint=fingerprint,
            cert_pem="synthetic-load-test",
        )
        gpus = []
        serial = 0
        for model, count in model_counts:
            for _ in range(count):
                serial += 1
                gpu_uuid = (
                    f"GPU-{host_index:08x}-{serial:04x}-4000-8000-"
                    f"{host_index * 1_000_000 + serial:012x}"
                )
                gpus.append(
                    {
                        "uuid": gpu_uuid,
                        "alias": str(serial),
                        "pci_bus_id": f"0000:{serial:02x}:00.0",
                        "model": model,
                        "vram_mb": 24564 if "4090" in model else 16384,
                        "driver_version": "580.178.04",
                        "temperature_c": 62,
                        "power_draw_w": 280,
                        "power_limit_w": 320,
                        "pcie_gen_current": 4,
                        "pcie_gen_max": 4,
                        "pcie_width_current": 16,
                        "pcie_width_max": 16,
                        "health": {"status": "ok", "detail": ""},
                        "mining_enabled": True,
                        "mining_active": True,
                        "hashrate_hs": 200_000_000_000_000.0,
                        "accepted_shares": 100,
                        "rejected_shares": 0,
                    }
                )
        core.heartbeat(
            host_id,
            {
                "hostname": host_id,
                "agent_version": "load-simulator",
                "cpu_model": "Synthetic CPU",
                "cpu_threads": 64,
                "memory_total_mb": 262144,
                "memory_available_mb": 250000,
                "cpu_load_1m": 0.5,
                "disk_total_gb": 4000,
                "disk_free_gb": 3500,
                "storage": storage_payload(),
                "network": {"tailscale_ip": f"100.64.0.{host_index}"},
                "instances": [],
                "gpus": gpus,
                "local_claims": [],
            },
        )
    return core


def storage_payload() -> dict[str, int]:
    gib = 1024**3
    return {
        "physical_total_bytes": 4000 * gib,
        "physical_available_bytes": 3500 * gib,
        "root_used_bytes": 500 * gib,
        "remaining_uncommitted_bytes": 3450 * gib,
        "customer_reserved_bytes": 0,
        "customer_actual_bytes": 0,
        "customer_materialized_bytes": 0,
        "unmaterialized_reserved_bytes": 0,
        "unused_reserved_bytes": 0,
        "infrastructure_used_bytes": 0,
    }


def hashlib_fingerprint(host_id: str) -> str:
    import hashlib

    return hashlib.sha256(("load-test-" + host_id).encode()).hexdigest()


class SyntheticInfra:
    def __init__(self, core: Orchestrator) -> None:
        self.core = core
        self.created: dict[str, dict[str, Any]] = {}
        self.by_key: dict[str, str] = {}

    def overview(self) -> dict[str, Any]:
        return self.core.overview()

    def operations_status(self) -> dict[str, Any]:
        return {
            "controller": {"state": "running", "database_integrity": "ok"},
            "backup": {"integrity": "ok"},
            "monitor": {"ok": True},
        }

    def gpu_events(self) -> list[dict[str, Any]]:
        return self.core.list_gpu_events()

    def standard_package_policy(self) -> dict[str, Any]:
        return self.core.standard_package_policy()

    def update_standard_package_policy(self, payload: dict[str, Any]) -> dict[str, Any]:
        return self.core.update_standard_package_policy(
            payload, actor="load-test"
        )

    def usage(self) -> dict[str, Any]:
        return {"intervals": []}

    def create_instance(
        self, payload: dict[str, Any], idempotency_key: str
    ) -> dict[str, Any]:
        existing = self.by_key.get(idempotency_key)
        if existing:
            return self.created[existing]
        request = dict(payload)
        request["idempotency_key"] = idempotency_key
        created = self.core.scheduler.create_instance(request)
        self.created[created["id"]] = created
        self.by_key[idempotency_key] = created["id"]
        return created

    def instance(self, instance_id: str) -> dict[str, Any]:
        return self.core.scheduler.get_instance(instance_id)

    def transition(self, instance_id: str, action: str) -> dict[str, Any]:
        if action == "stop":
            return self.core.request_stop(instance_id)
        if action == "start":
            return self.core.request_start(instance_id)
        if action == "terminate":
            return self.core.request_terminate(instance_id)
        raise ValueError("unsupported transition")

    def metrics(self, instance_id: str) -> dict[str, Any]:
        return {"instance_id": instance_id, "metrics": []}

    def logs(self, instance_id: str, tail: int = 200) -> dict[str, Any]:
        return {"instance_id": instance_id, "logs": ""}

    def model_cache_action(
        self, host_id: str, action: str, payload: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        return {"host_id": host_id, "action": action, "state": "started"}


def commercial_load(
    core: Orchestrator,
    root: Path,
    *,
    requests: int,
    concurrency: int,
) -> dict[str, Any]:
    config = {
        "database": str(root / "commercial-load.db"),
        "migrations_dir": str(ROOT / "commercial" / "migrations"),
        "static_dir": str(root / "static"),
        "bind": "127.0.0.1",
        "port": 0,
        "public_origin": "http://127.0.0.1",
        "allowed_origins": ["http://127.0.0.1"],
        "secure_origins": [],
        "cookie_secure": False,
        "session_cookie": "coresome_session",
        "csrf_cookie": "coresome_csrf",
        "registration_mode": "invite",
        "balance_enforcement": True,
        "login_max_attempts": 5,
        "login_window_s": 900,
        "login_lockout_s": 900,
        "infra": {"base_url": "https://unused", "ca_cert": "unused", "token_file": "unused"},
    }
    service = CommercialService(config, infra=SyntheticInfra(core))
    offers = service.public_offers({"min_gpus": "1"})["offers"]
    if not offers:
        raise RuntimeError("synthetic fleet produced no public offers")
    offer_id = str(offers[0]["id"])
    server = CommercialHTTPServer(
        ("127.0.0.1", 0), Handler, {"service": service, "config": config}
    )
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{server.server_address[1]}"
    paths = [
        "/api/v1/public/offers?min_gpus=1",
        "/api/v1/public/pricing",
        "/api/v1/public/models",
        "/api/v1/public/apps",
        f"/api/v1/public/pricing/quote?offer_id={offer_id}&template_id=ubuntu-cuda&gpu_count=1&storage_gb=20",
    ]
    timings: list[float] = []
    statuses: list[int] = []
    failures: list[str] = []

    def one(index: int) -> None:
        started = time.perf_counter()
        try:
            with urllib.request.urlopen(
                base + paths[index % len(paths)], timeout=10
            ) as response:
                response.read()
                statuses.append(response.status)
        except Exception as error:
            failures.append(type(error).__name__)
        finally:
            timings.append((time.perf_counter() - started) * 1000)

    try:
        with concurrent.futures.ThreadPoolExecutor(
            max_workers=concurrency
        ) as pool:
            list(pool.map(one, range(requests)))
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=3)
    return {
        "requests": requests,
        "concurrency": concurrency,
        "offers": len(offers),
        "successful_2xx": sum(200 <= status < 300 for status in statuses),
        "failures": len(failures),
        "latency": latency_summary(timings),
    }


def run_load(args: argparse.Namespace) -> dict[str, Any]:
    if args.single_cpu:
        os.sched_setaffinity(0, {0})
    with tempfile.TemporaryDirectory(prefix="coresome-phase4-load-") as temporary:
        root = Path(temporary)
        config = {
            "heartbeat_timeout_s": 300,
            "command_timeout_s": 120,
            "host_vcpu_reserve": 4,
            "host_memory_reserve_mb": 8192,
            "host_disk_reserve_gb": 50,
            "storage_infrastructure_reserve_gb": 50,
            "resource_fairness": {"gpu_proportional": True, "max_share_fraction": 1.0},
            "quarantined_gpu_uuids": {},
        }
        database = Database(root / "control-load.db", ROOT / "migrations")
        database.migrate()
        core = build_synthetic_fleet(database, config)
        initial = core.overview()["summary"]

        heartbeat_timings: list[float] = []
        snapshot = core.overview()
        for _ in range(args.heartbeat_rounds):
            for host_id, _, _ in HOST_SPECS:
                host_gpus = []
                for gpu in snapshot["gpus"]:
                    if gpu["host_id"] != host_id:
                        continue
                    host_gpus.append(
                        {
                            "uuid": gpu["uuid"],
                            "alias": gpu["alias"],
                            "pci_bus_id": gpu["pci_bus_id"],
                            "model": gpu["model"],
                            "vram_mb": gpu["vram_mb"],
                            "driver_version": gpu["driver_version"],
                            "temperature_c": gpu["temperature_c"],
                            "power_draw_w": gpu["power_draw_w"],
                            "power_limit_w": gpu["power_limit_w"],
                            "pcie_gen_current": gpu["pcie"]["gen_current"],
                            "pcie_gen_max": gpu["pcie"]["gen_max"],
                            "pcie_width_current": gpu["pcie"]["width_current"],
                            "pcie_width_max": gpu["pcie"]["width_max"],
                            "health": {"status": "ok", "detail": ""},
                            "mining_enabled": True,
                            "mining_active": True,
                            "hashrate_hs": gpu["hashrate_hs"],
                            "accepted_shares": gpu["accepted_shares"],
                            "rejected_shares": gpu["rejected_shares"],
                        }
                    )
                payload = {
                    "hostname": host_id,
                    "agent_version": "load-simulator",
                    "cpu_model": "Synthetic CPU",
                    "cpu_threads": 64,
                    "memory_total_mb": 262144,
                    "memory_available_mb": 250000,
                    "cpu_load_1m": 0.5,
                    "disk_total_gb": 4000,
                    "disk_free_gb": 3500,
                    "storage": storage_payload(),
                    "instances": [],
                    "gpus": host_gpus,
                    "local_claims": [],
                }
                started = time.perf_counter()
                core.heartbeat(host_id, payload)
                heartbeat_timings.append((time.perf_counter() - started) * 1000)

        api_load = commercial_load(
            core,
            root,
            requests=args.api_requests,
            concurrency=args.concurrency,
        )

        request_template = {
            "name": "synthetic-load-instance",
            "image": "coresome/cuda-ubuntu:phase1",
            "gpu_count": 1,
            "vcpus": 2,
            "memory_mb": 8192,
            "disk_gb": 20,
            "ssh_public_key": SSH_KEY,
            "env": {"LOAD_TEST": "synthetic"},
        }

        def create(payload_value: dict[str, Any]) -> tuple[bool, float, str]:
            started = time.perf_counter()
            try:
                created = core.scheduler.create_instance(payload_value)
                return True, (time.perf_counter() - started) * 1000, created["id"]
            except Exception as error:
                return False, (time.perf_counter() - started) * 1000, type(error).__name__

        duplicate_key = "phase4-load-duplicate"
        duplicate_payload = {**request_template, "idempotency_key": duplicate_key}
        duplicate_timings: list[float] = []
        duplicate_ids: list[str] = []
        with concurrent.futures.ThreadPoolExecutor(
            max_workers=min(16, args.concurrency)
        ) as pool:
            for success, latency, value in pool.map(
                create, [duplicate_payload] * args.duplicate_requests
            ):
                if success:
                    duplicate_ids.append(value)
                duplicate_timings.append(latency)
        if len(set(duplicate_ids)) != 1:
            raise RuntimeError("concurrent idempotency requests created multiple instances")

        unique_payloads = [
            {
                **request_template,
                "name": f"synthetic-load-{index:03d}",
                "idempotency_key": f"phase4-load-{index:03d}",
            }
            for index in range(initial["gpus_total"] - 1)
        ]
        create_timings: list[float] = []
        create_success = 0
        create_errors: list[str] = []
        with concurrent.futures.ThreadPoolExecutor(
            max_workers=args.concurrency
        ) as pool:
            for success, latency, value in pool.map(create, unique_payloads):
                create_timings.append(latency)
                if success:
                    create_success += 1
                else:
                    create_errors.append(value)

        overflow_results = [create(dict(request_template)) for _ in range(40)]
        final = core.overview()["summary"]
        connection = database.connect()
        try:
            claim_count = int(
                connection.execute("SELECT count(*) FROM gpu_claims").fetchone()[0]
            )
            duplicate_claim_count = int(
                connection.execute(
                    "SELECT count(*) FROM (SELECT gpu_uuid FROM gpu_claims "
                    "GROUP BY gpu_uuid HAVING count(*) > 1)"
                ).fetchone()[0]
            )
            overcommitted_hosts = int(
                connection.execute(
                    """
                    SELECT count(*) FROM (
                        SELECT a.host_id,
                               SUM(a.vcpus) AS vcpus,
                               SUM(a.memory_mb) AS memory_mb,
                               SUM(a.storage_bytes) AS storage_bytes,
                               h.usable_vcpus,
                               h.usable_memory_mb,
                               h.storage_uncommitted_bytes
                        FROM allocations a
                        JOIN hosts h ON h.host_id = a.host_id
                        WHERE a.status IN ('RESERVED', 'PROVISIONING', 'ACTIVE')
                        GROUP BY a.host_id
                        HAVING vcpus > h.usable_vcpus
                            OR memory_mb > h.usable_memory_mb
                            OR storage_bytes > h.storage_uncommitted_bytes
                    )
                    """
                ).fetchone()[0]
            )
        finally:
            connection.close()

        invariants = {
            "expected_gpus": 70,
            "initial_gpus": initial["gpus_total"],
            "final_gpu_claims": claim_count,
            "duplicate_gpu_claims": duplicate_claim_count,
            "overcommitted_hosts": overcommitted_hosts,
            "unique_create_successes": create_success,
            "unique_create_failures": len(create_errors),
            "overflow_rejected": sum(not item[0] for item in overflow_results),
            "overflow_succeeded": sum(item[0] for item in overflow_results),
            "duplicate_requests": args.duplicate_requests,
            "duplicate_unique_instance_ids": len(set(duplicate_ids)),
            "gpus_available_before": initial["gpus_available"],
            "gpus_available_after": final["gpus_available"],
        }
        passed = (
            initial["gpus_total"] == 70
            and claim_count == 70
            and duplicate_claim_count == 0
            and overcommitted_hosts == 0
            and create_success == 69
            and overlap_rejected_expectation(overflow_results)
            and len(set(duplicate_ids)) == 1
        )
        return {
            "simulated_capacity": True,
            "real_hardware_measured": False,
            "single_cpu_affinity": bool(args.single_cpu),
            "fleet": {
                "hosts": len(HOST_SPECS),
                "gpus": initial["gpus_total"],
                "models": sorted({model for _, _, values in HOST_SPECS for model, _ in values}),
            },
            "telemetry": {
                "heartbeats": len(heartbeat_timings),
                "latency": latency_summary(heartbeat_timings),
            },
            "commercial_api": api_load,
            "scheduler": {
                "duplicate_idempotency_latency": latency_summary(duplicate_timings),
                "unique_create_latency": latency_summary(create_timings),
                "invariants": invariants,
                "passed": passed,
            },
        }


def overlap_rejected_expectation(results: list[tuple[bool, float, str]]) -> bool:
    return all(not success and value == "NoCapacityError" for success, _, value in results)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--api-requests", type=int, default=400)
    parser.add_argument("--concurrency", type=int, default=32)
    parser.add_argument("--duplicate-requests", type=int, default=20)
    parser.add_argument("--heartbeat-rounds", type=int, default=10)
    parser.add_argument("--single-cpu", action="store_true")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if not 1 <= args.concurrency <= 128:
        raise SystemExit("concurrency must be between 1 and 128")
    if not 1 <= args.api_requests <= 10000:
        raise SystemExit("api-requests must be between 1 and 10000")
    report = run_load(args)
    rendered = json.dumps(report, indent=2, sort_keys=True) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered, encoding="utf-8")
    print(rendered, end="")
    return 0 if report["scheduler"]["passed"] and report["commercial_api"]["failures"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
