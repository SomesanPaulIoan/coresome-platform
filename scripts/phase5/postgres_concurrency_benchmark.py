#!/usr/bin/env python3
"""Repeat the 70-GPU scheduler concurrency benchmark on disposable PostgreSQL."""

from __future__ import annotations

import argparse
import concurrent.futures
import hashlib
import ipaddress
import json
import math
import os
import secrets
import sys
import time
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

import psycopg

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from coresome.core import Orchestrator
from coresome.database import Database
from commercial.financial_ledger import FinancialLedger


def database_url(base: str, name: str) -> str:
    parsed = urlsplit(base)
    return urlunsplit((parsed.scheme, parsed.netloc, "/" + name, parsed.query, parsed.fragment))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--admin-url",
        default=os.environ.get(
            "CORESOME_TEST_POSTGRES_ADMIN_URL",
            "postgresql://postgres@127.0.0.1:55432/postgres",
        ),
    )
    parser.add_argument("--requests", type=int, default=100)
    parser.add_argument("--workers", type=int, default=32)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    host = urlsplit(args.admin_url).hostname or ""
    try:
        loopback = host == "localhost" or ipaddress.ip_address(host).is_loopback
    except ValueError:
        loopback = False
    if not loopback and not os.environ.get("CORESOME_BENCH_ALLOW_REMOTE"):
        raise SystemExit(
            "refusing to create a benchmark database on a remote PostgreSQL host"
        )
    name = "coresome_p5_bench_" + secrets.token_hex(5)
    finance_name = name + "_finance"
    target_url = database_url(args.admin_url, name)
    finance_url = database_url(args.admin_url, finance_name)
    admin = psycopg.connect(args.admin_url, autocommit=True)
    try:
        admin.execute(f'CREATE DATABASE "{name}" TEMPLATE template0 ENCODING \'UTF8\'')
        admin.execute(
            f'CREATE DATABASE "{finance_name}" TEMPLATE template0 ENCODING \'UTF8\''
        )
        database = Database(
            target_url, ROOT / "migrations", postgres_pool_max=16
        )
        finance_database = Database(
            finance_url,
            ROOT / "commercial" / "migrations",
            postgres_pool_max=16,
        )
        try:
            database.migrate()
            finance_database.migrate()
            ledger = FinancialLedger(finance_database)
            finance_connection = finance_database.connect()
            try:
                with finance_database.transaction(finance_connection):
                    finance_connection.execute(
                        """
                        INSERT INTO users(
                            id, email, display_name, password_hash, role, status,
                            email_verified, theme_preference, created_at, updated_at
                        ) VALUES (
                            'bench-owner', 'bench-finance@example.invalid',
                            'Benchmark Owner', 'synthetic', 'customer', 'APPROVED',
                            1, 'dark', ?, ?
                        )
                        """,
                        (1, 1),
                    )
                    ledger.append(
                        finance_connection,
                        user_id="bench-owner",
                        entry_type="CREDIT_PURCHASE",
                        amount_units=1_000_000_000_000,
                        idempotency_key="benchmark-finance-seed",
                        description="Synthetic benchmark opening credit",
                        created_by="benchmark",
                        now=1,
                    )
            finally:
                finance_connection.close()
            config = {
                "heartbeat_timeout_s": 60,
                "command_timeout_s": 120,
                "host_vcpu_reserve": 4,
                "host_memory_reserve_mb": 8192,
                "host_disk_reserve_gb": 50,
                "storage_infrastructure_reserve_gb": 50,
                "resource_fairness": {
                    "gpu_proportional": True,
                    "max_share_fraction": 1.0,
                },
                "quarantined_gpu_uuids": {},
            }
            core = Orchestrator(database, config)
            for host_id, count in (("rig1", 20), ("rig2", 20), ("rig3", 20), ("rig4", 10)):
                token, _ = core.create_enrollment_token(host_id, host_id, "benchmark")
                core.complete_enrollment(
                    host_id=host_id,
                    token=token,
                    cert_fingerprint=hashlib.sha256(host_id.encode()).hexdigest(),
                    cert_pem="synthetic-benchmark-only",
                )
                gpus = []
                for index in range(count):
                    gpus.append(
                        {
                            "uuid": f"GPU-{host_id}-{index:04d}-0000-000000000000",
                            "alias": f"{index:02x}",
                            "pci_bus_id": f"0000:{index + 1:02x}:00.0",
                            "model": "Synthetic 70-GPU Test",
                            "vram_mb": 16000,
                            "driver_version": "580.0",
                            "temperature_c": 55,
                            "power_draw_w": 200,
                            "power_limit_w": 320,
                            "pcie_gen_current": 4,
                            "pcie_gen_max": 4,
                            "pcie_width_current": 16,
                            "pcie_width_max": 16,
                            "health": {"status": "ok", "detail": ""},
                            "mining_enabled": True,
                            "mining_active": True,
                            "hashrate_hs": 1e12,
                            "accepted_shares": 10,
                            "rejected_shares": 0,
                        }
                    )
                core.heartbeat(
                    host_id,
                    {
                        "hostname": host_id,
                        "agent_version": "synthetic",
                        "cpu_model": "Synthetic EPYC",
                        "cpu_threads": 192,
                        "memory_total_mb": 262144,
                        "disk_total_gb": 4000,
                        "disk_free_gb": 3800,
                        "network": {"tailscale_ip": "100.64.0.1"},
                        "instances": [],
                        "gpus": gpus,
                    },
                )
            ssh_key = "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAITestKeyForUnitTestsOnly test@coresome"
            results: list[tuple[bool, float, str]] = []
            financial_results: list[tuple[bool, float, str]] = []

            def allocate(index: int) -> None:
                started = time.monotonic()
                try:
                    core.scheduler.create_instance(
                        {
                            "name": f"bench-{index:03d}",
                            "owner": "customer:benchmark",
                            "image": "coresome/cuda:test",
                            "gpu_count": 1,
                            "vcpus": 4,
                            "memory_mb": 8192,
                            "disk_gb": 20,
                            "ssh_public_key": ssh_key,
                            "idempotency_key": f"bench-{index:03d}",
                        }
                    )
                    result = (True, (time.monotonic() - started) * 1000, "")
                except Exception as error:
                    result = (
                        False,
                        (time.monotonic() - started) * 1000,
                        type(error).__name__,
                    )
                results.append(result)

            def financial_event(index: int) -> None:
                started = time.monotonic()
                connection = finance_database.connect()
                try:
                    with finance_database.transaction(connection):
                        ledger.append(
                            connection,
                            user_id="bench-owner",
                            entry_type="ADMIN_ADJUSTMENT",
                            amount_units=1_000,
                            idempotency_key=f"benchmark-finance-{index:04d}",
                            description="Concurrent benchmark credit adjustment",
                            created_by="benchmark",
                        )
                    result = (True, (time.monotonic() - started) * 1000, "")
                except Exception as error:
                    result = (
                        False,
                        (time.monotonic() - started) * 1000,
                        type(error).__name__,
                    )
                finally:
                    connection.close()
                financial_results.append(result)

            started = time.monotonic()
            with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as executor:
                allocation_futures = [
                    executor.submit(allocate, index)
                    for index in range(args.requests)
                ]
                financial_futures = [
                    executor.submit(financial_event, index)
                    for index in range(args.requests)
                ]
                for future in allocation_futures + financial_futures:
                    future.result()
            elapsed = time.monotonic() - started
            latencies = sorted(item[1] for item in results)
            finance_latencies = sorted(item[1] for item in financial_results)
            connection = database.connect()
            try:
                counts = connection.execute(
                    "SELECT count(*) AS claims, count(DISTINCT gpu_uuid) AS unique_gpus FROM gpu_claims"
                ).fetchone()
                duplicate_groups = connection.execute(
                    "SELECT count(*) AS c FROM (SELECT gpu_uuid FROM gpu_claims "
                    "GROUP BY gpu_uuid HAVING count(*) > 1)"
                ).fetchone()["c"]
            finally:
                connection.close()
            finance_connection = finance_database.connect()
            try:
                finance_counts = finance_connection.execute(
                    """
                    SELECT
                        (SELECT count(*) FROM real_credit_ledger) AS entries,
                        (SELECT count(*) FROM real_credit_ledger
                          WHERE entry_type = 'ADMIN_ADJUSTMENT') AS concurrent_entries,
                        (SELECT COALESCE(SUM(amount_units), 0) FROM real_credit_ledger) AS balance_units,
                        (SELECT count(*) FROM (
                            SELECT balance_after_units,
                                   SUM(amount_units) OVER (
                                       PARTITION BY user_id
                                       ORDER BY created_at, id
                                       ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
                                   ) AS running_units
                            FROM real_credit_ledger
                        ) mismatch WHERE balance_after_units <> running_units) AS chain_mismatches
                    """
                ).fetchone()
            finally:
                finance_connection.close()
            p50 = latencies[max(0, math.ceil(len(latencies) * 0.50) - 1)]
            p95 = latencies[max(0, math.ceil(len(latencies) * 0.95) - 1)]
            finance_p50 = finance_latencies[
                max(0, math.ceil(len(finance_latencies) * 0.50) - 1)
            ]
            finance_p95 = finance_latencies[
                max(0, math.ceil(len(finance_latencies) * 0.95) - 1)
            ]
            report = {
                "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                "backend": "postgresql",
                "database": name,
                "gpus": 70,
                "requests": args.requests,
                "workers": args.workers,
                "successful_allocations": sum(1 for item in results if item[0]),
                "no_capacity_responses": sum(
                    1 for item in results if not item[0] and item[2] == "NoCapacityError"
                ),
                "unexpected_errors": sorted(
                    {item[2] for item in results if not item[0] and item[2] != "NoCapacityError"}
                ),
                "claims": int(counts["claims"]),
                "unique_claimed_gpus": int(counts["unique_gpus"]),
                "duplicate_gpu_claims": int(duplicate_groups),
                "latency_ms": {
                    "p50": round(p50, 3),
                    "p95": round(p95, 3),
                    "max": round(max(latencies), 3),
                },
                "elapsed_seconds": round(elapsed, 3),
                "concurrent_financial_events": {
                    "requests": args.requests,
                    "successful": sum(1 for item in financial_results if item[0]),
                    "unexpected_errors": sorted(
                        {
                            item[2]
                            for item in financial_results
                            if not item[0]
                        }
                    ),
                    "ledger_entries": int(finance_counts["entries"]),
                    "concurrent_entries": int(finance_counts["concurrent_entries"]),
                    "balance_units": int(finance_counts["balance_units"]),
                    "expected_balance_units": 1_000_000_000_000
                    + args.requests * 1_000,
                    "balance_chain_mismatches": int(
                        finance_counts["chain_mismatches"]
                    ),
                    "latency_ms": {
                        "p50": round(finance_p50, 3),
                        "p95": round(finance_p95, 3),
                        "max": round(max(finance_latencies), 3),
                    },
                },
            }
            rendered = json.dumps(report, indent=2, sort_keys=True) + "\n"
            if args.output:
                args.output.parent.mkdir(parents=True, exist_ok=True)
                args.output.write_text(rendered, encoding="utf-8")
                os.chmod(args.output, 0o600)
            print(rendered, end="")
            if (
                report["successful_allocations"] != 70
                or report["claims"] != 70
                or report["unique_claimed_gpus"] != 70
                or report["duplicate_gpu_claims"] != 0
                or report["unexpected_errors"]
                or report["concurrent_financial_events"]["successful"]
                != args.requests
                or report["concurrent_financial_events"]["unexpected_errors"]
                or report["concurrent_financial_events"]["concurrent_entries"]
                != args.requests
                or report["concurrent_financial_events"]["balance_units"]
                != report["concurrent_financial_events"]["expected_balance_units"]
                or report["concurrent_financial_events"]["balance_chain_mismatches"]
                != 0
            ):
                return 1
        finally:
            database.close()
            finance_database.close()
    finally:
        for database_name in (name, finance_name):
            admin.execute(
                "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
                "WHERE datname = %s AND pid <> pg_backend_pid()",
                (database_name,),
            )
            admin.execute(f'DROP DATABASE IF EXISTS "{database_name}"')
        admin.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
