#!/usr/bin/env python3
"""Controlled two-account Phase 3C live acceptance against public HTTPS.

The script never prints credentials or secret-bearing URLs. It creates two
isolated deployments on Rig 2, verifies Stop releases compute while files stay
available through the GPU-less storage service, reallocates the host to a
second account, asserts isolation and capacity failures, then restarts and
terminates both test deployments.
"""

from __future__ import annotations

import argparse
import hashlib
import http.cookiejar
import io
import json
import secrets
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path
from typing import Any


BASE = "https://31.97.46.227:8443"
RTX_4090 = "NVIDIA GeForce RTX 4090"


class ClientError(RuntimeError):
    def __init__(self, status: int, payload: Any) -> None:
        super().__init__(f"HTTP {status}")
        self.status = status
        self.payload = payload


class Account:
    def __init__(self, email: str, password: str, label: str) -> None:
        self.email = email
        self.password = password
        self.label = label
        self.jar = http.cookiejar.CookieJar()
        self.opener = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(self.jar),
            urllib.request.HTTPSHandler(context=ssl.create_default_context()),
        )

    def cookies(self) -> dict[str, str]:
        return {cookie.name: cookie.value for cookie in self.jar}

    def request(
        self,
        method: str,
        path: str,
        *,
        body: Any = None,
        raw: bytes | None = None,
        headers: dict[str, str] | None = None,
        timeout: float = 30,
        allow_error: bool = False,
    ) -> tuple[int, Any, bytes]:
        request_headers = {"Accept": "application/json", **(headers or {})}
        if raw is not None:
            data = raw
        elif body is not None:
            data = json.dumps(body, separators=(",", ":")).encode("utf-8")
            request_headers.setdefault("Content-Type", "application/json")
        else:
            data = None
        request = urllib.request.Request(
            BASE + path, data=data, headers=request_headers, method=method
        )
        try:
            with self.opener.open(request, timeout=timeout) as response:
                content = response.read()
                status = response.status
        except urllib.error.HTTPError as error:
            content = error.read()
            status = error.code
            if not allow_error:
                try:
                    payload = json.loads(content.decode("utf-8"))
                except Exception:
                    payload = {}
                raise ClientError(status, payload) from error
        content_type = ""
        try:
            if content and content.lstrip().startswith((b"{", b"[")):
                payload = json.loads(content.decode("utf-8"))
                content_type = "json"
            else:
                payload = None
        except Exception:
            payload = None
        return status, payload, content

    def login(self) -> None:
        status, payload, _ = self.request(
            "POST",
            "/api/v1/auth/login",
            body={"email": self.email, "password": self.password},
            headers={"Origin": BASE},
        )
        if status != 200 or not (payload or {}).get("authenticated", True):
            raise RuntimeError(f"login failed for {self.label}")
        status, session, _ = self.request("GET", "/api/v1/auth/session")
        if status != 200 or not session.get("authenticated"):
            raise RuntimeError(f"session verification failed for {self.label}")

    def dashboard_write(
        self,
        method: str,
        path: str,
        body: dict[str, Any] | None = None,
        *,
        idempotency_key: str | None = None,
        allow_error: bool = False,
    ) -> tuple[int, Any]:
        csrf = self.cookies().get("coresome_csrf", "")
        headers = {"Origin": BASE, "X-CSRF-Token": csrf}
        if idempotency_key:
            headers["Idempotency-Key"] = idempotency_key
        status, payload, _ = self.request(
            method,
            path,
            body=(body if body is not None else {})
            if method in {"POST", "PUT"}
            else None,
            headers=headers,
            allow_error=allow_error,
        )
        return status, payload

    def open_files_session(self, deployment_id: str) -> str:
        status, payload = self.dashboard_write(
            "POST",
            f"/api/v1/instances/{urllib.parse.quote(deployment_id)}/workspace/grants",
            {"tool": "files"},
        )
        if status not in {200, 201}:
            raise RuntimeError(f"files grant failed: HTTP {status}")
        fragment = str(payload["connect_url"]).split("#", 1)[1]
        code = urllib.parse.parse_qs(fragment)["code"][0]
        status, _, _ = self.request(
            "POST",
            "/session/consume",
            body={"code": code},
            headers={"Origin": BASE},
        )
        if status != 201:
            raise RuntimeError(f"files connect failed: HTTP {status}")
        status, session, _ = self.request(
            "GET", f"/w/{urllib.parse.quote(deployment_id)}/files/api/session"
        )
        if status != 200:
            raise RuntimeError(f"files session failed: HTTP {status}")
        return str(session["csrf_token"])

    def files_request(
        self,
        deployment_id: str,
        csrf: str,
        method: str,
        operation: str,
        *,
        body: Any = None,
        raw: bytes | None = None,
        headers: dict[str, str] | None = None,
        allow_error: bool = False,
    ) -> tuple[int, Any, bytes]:
        return self.request(
            method,
            f"/w/{urllib.parse.quote(deployment_id)}/files/api/{operation}",
            body=body,
            raw=raw,
            headers={
                "Origin": BASE,
                "X-Coresome-CSRF": csrf,
                **(headers or {}),
            },
            allow_error=allow_error,
        )

    def upload_file(
        self, deployment_id: str, csrf: str, path: str, content: bytes
    ) -> None:
        upload_id = secrets.token_hex(16)
        status, initialized, _ = self.files_request(
            deployment_id,
            csrf,
            "POST",
            "uploads/init",
            body={"upload_id": upload_id, "path": path, "size": len(content)},
        )
        if status not in {200, 201} or int(initialized.get("offset") or 0) != 0:
            raise RuntimeError("upload initialization failed")
        digest = hashlib.sha256(content).hexdigest()
        query = urllib.parse.urlencode(
            {
                "path": path,
                "offset": 0,
                "size": len(content),
                "final": "true",
                "sha256": digest,
            }
        )
        status, result, _ = self.files_request(
            deployment_id,
            csrf,
            "PUT",
            f"uploads/{upload_id}?{query}",
            raw=content,
            headers={"Content-Type": "application/octet-stream"},
        )
        if status != 200 or not result.get("finalized"):
            raise RuntimeError("upload finalization failed")


def wait_for_status(
    account: Account, deployment_id: str, wanted: set[str], timeout: float = 240
) -> dict[str, Any]:
    deadline = time.monotonic() + timeout
    last: dict[str, Any] = {}
    while time.monotonic() < deadline:
        status, payload, _ = account.request(
            "GET", f"/api/v1/instances/{urllib.parse.quote(deployment_id)}"
        )
        if status != 200:
            raise RuntimeError(f"instance poll failed: HTTP {status}")
        last = payload
        if payload.get("status") in wanted:
            return payload
        if payload.get("status") in {"FAILED", "TERMINATED"} and "FAILED" not in wanted:
            raise RuntimeError(
                f"instance entered {payload.get('status')}: {payload.get('status_reason')}"
            )
        time.sleep(2)
    raise TimeoutError(f"instance did not reach {sorted(wanted)}; last={last.get('status')}")


def quote(account: Account, offer_id: str, template: str, count: int, storage: int) -> dict[str, Any]:
    query = urllib.parse.urlencode(
        {
            "offer_id": offer_id,
            "template_id": template,
            "gpu_count": count,
            "storage_gb": storage,
        }
    )
    status, payload, _ = account.request(
        "GET", f"/api/v1/public/pricing/quote?{query}", allow_error=True
    )
    if status != 200:
        raise RuntimeError(
            "quote failed "
            f"status={status} code={(payload or {}).get('error')} "
            f"message={(payload or {}).get('message')}"
        )
    return payload


def configuration(
    account: Account,
    offer_id: str,
    template: str,
    count: int,
) -> dict[str, Any]:
    query = urllib.parse.urlencode(
        {
            "offer_id": offer_id,
            "template_id": template,
            "gpu_count": count,
        }
    )
    status, payload, _ = account.request(
        "GET", f"/api/v1/public/configuration?{query}", allow_error=True
    )
    if status != 200:
        raise RuntimeError(
            "configuration failed "
            f"status={status} code={(payload or {}).get('error')} "
            f"message={(payload or {}).get('message')}"
        )
    return payload


def deploy(
    account: Account,
    name: str,
    offer_id: str,
    template: str,
    count: int,
    storage: int,
) -> tuple[str, dict[str, Any]]:
    priced = quote(account, offer_id, template, count, storage)
    status, payload = account.dashboard_write(
        "POST",
        "/api/v1/instances",
        {
            "name": name,
            "offer_id": offer_id,
            "template_id": template,
            "gpu_count": count,
            "storage_gb": storage,
            "ssh_key_id": "",
            "expected_pricing_version": priced["pricing_version"],
            "expected_policy_version": priced["policy_version"],
            "expected_hourly_usd": priced["totals"]["per_hour_usd"],
            "env": {},
        },
        idempotency_key="phase3c-live-" + secrets.token_hex(12),
    )
    if status not in {200, 202}:
        raise RuntimeError(f"deployment rejected: HTTP {status} {payload.get('error')}")
    return str(payload["id"]), priced


def terminate(account: Account, deployment_id: str) -> dict[str, Any]:
    status, payload = account.dashboard_write(
        "POST",
        f"/api/v1/instances/{urllib.parse.quote(deployment_id)}/terminate",
        {"acknowledge_data_loss": True},
        allow_error=True,
    )
    if status not in {200, 202, 409}:
        raise RuntimeError(f"termination request failed: HTTP {status}")
    return wait_for_status(account, deployment_id, {"TERMINATED", "FAILED"})


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--accounts", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.accounts.stat().st_mode & 0o077:
        raise SystemExit("accounts file must be mode 0600")
    raw = json.loads(args.accounts.read_text(encoding="utf-8"))
    accounts = [
        Account(item["email"], item["password"], item["label"])
        for item in raw["accounts"]
    ]
    customer_a, customer_b = accounts
    customer_a.login()
    customer_b.login()
    evidence: dict[str, Any] = {
        "phase": "3C",
        "started_at": int(time.time()),
        "base_url": BASE,
        "credentials_recorded": False,
        "deployments": {},
        "checks": {},
    }
    deployment_a = ""
    deployment_b = ""
    deployment_b_extra = ""
    deployment_b_full = ""
    try:
        status, offers, _ = customer_a.request("GET", "/api/v1/public/offers")
        offer = next(
            item
            for item in offers["offers"]
            if item["model"] == RTX_4090
            and item.get("deployable")
            and int(item.get("available_count") or 0) >= 5
        )
        offer_id = offer["id"]
        constraints_five = configuration(
            customer_a, offer_id, "ubuntu-cuda", 5
        )
        deployment_a, quote_a = deploy(
            customer_a, "phase3c-live-a", offer_id, "ubuntu-cuda", 1, 20
        )
        if abs(float(quote_a["totals"]["per_hour_usd"]) - 0.35) > 0.00000001:
            raise RuntimeError("unexpected one-GPU RTX 4090 hourly quote")
        ready_a = wait_for_status(customer_a, deployment_a, {"READY"})
        csrf_a = customer_a.open_files_session(deployment_a)
        original_bytes = (
            b"Coresome Phase 3C live retained workspace\n"
            + secrets.token_bytes(65536)
        )
        original_sha = hashlib.sha256(original_bytes).hexdigest()
        customer_a.upload_file(
            deployment_a, csrf_a, "/phase3c-retained.bin", original_bytes
        )
        status, _, download = customer_a.files_request(
            deployment_a, csrf_a, "GET", "download?path=%2Fphase3c-retained.bin"
        )
        if status != 200 or download != original_bytes:
            raise RuntimeError(
                "running file round trip failed "
                f"status={status} expected_bytes={len(original_bytes)} "
                f"actual_bytes={len(download)} "
                f"expected_sha256={original_sha} "
                f"actual_sha256={hashlib.sha256(download).hexdigest()}"
            )

        status, stop_payload = customer_a.dashboard_write(
            "POST",
            f"/api/v1/instances/{deployment_a}/stop",
            {},
        )
        if status not in {200, 202}:
            raise RuntimeError(f"stop request failed: HTTP {status}")
        stopped = wait_for_status(customer_a, deployment_a, {"STOPPED"})
        if not stopped["storage"]["gpu_released"]:
            raise RuntimeError("Stop did not report GPU release")
        status, _ = customer_a.dashboard_write(
            "DELETE",
            f"/api/v1/instances/{deployment_a}/workspace/sessions?tool=files",
            allow_error=True,
        )
        status_b, payload_b, _ = customer_b.request(
            "GET", f"/api/v1/instances/{deployment_a}", allow_error=True
        )
        if status_b != 404:
            raise RuntimeError("cross-account instance read was not hidden")

        _, stopped_billing, _ = customer_a.request("GET", "/api/v1/billing/summary")
        stopped_rate = float(stopped_billing["current_spending_rate_usd"])
        stopped_open_kinds = {
            item["charge_kind"]
            for item in stopped_billing["usage"]
            if item["deployment_id"] == deployment_a and item["open"]
        }
        if "COMPUTE_RUNNING" in stopped_open_kinds or "STOPPED_STORAGE" not in stopped_open_kinds:
            raise RuntimeError("stopped billing did not switch from compute to storage-only")
        if abs(stopped_rate - 0.00083333) > 0.000001:
            raise RuntimeError(f"unexpected 20 GiB stopped hourly rate: {stopped_rate}")

        deployment_b, quote_b = deploy(
            customer_b, "phase3c-live-b", offer_id, "ubuntu-cuda", 4, 80
        )
        ready_b = wait_for_status(customer_b, deployment_b, {"READY"}, timeout=300)
        if abs(float(quote_b["totals"]["per_hour_usd"]) - 1.40) > 0.00000001:
            raise RuntimeError("unexpected four-GPU RTX 4090 hourly quote")

        csrf_stopped = customer_a.open_files_session(deployment_a)
        status, _, download_stopped = customer_a.files_request(
            deployment_a,
            csrf_stopped,
            "GET",
            "download?path=%2Fphase3c-retained.bin",
        )
        stopped_download_sha = hashlib.sha256(download_stopped).hexdigest()
        if status != 200 or stopped_download_sha != original_sha:
            raise RuntimeError("stopped storage-only download checksum mismatch")
        extra = b"uploaded while compute was stopped\n" + secrets.token_bytes(32768)
        customer_a.upload_file(
            deployment_a, csrf_stopped, "/phase3c-stopped-upload.bin", extra
        )
        status, archive, _ = customer_a.files_request(
            deployment_a,
            csrf_stopped,
            "POST",
            "archive",
            body={"paths": ["/phase3c-retained.bin", "/phase3c-stopped-upload.bin"]},
        )
        if status != 200 or not str(archive.get("url") or "").startswith("/w/"):
            raise RuntimeError("stopped ZIP archive request failed")
        status, _, archive_bytes = customer_a.request("GET", archive["url"])
        with zipfile.ZipFile(io.BytesIO(archive_bytes)) as bundle:
            if bundle.testzip() is not None:
                raise RuntimeError("ZIP CRC verification failed")
            names = sorted(bundle.namelist())
            if names != ["phase3c-retained.bin", "phase3c-stopped-upload.bin"]:
                raise RuntimeError("ZIP contents did not match selection")

        _, status_payload, _ = customer_a.request("GET", "/api/v1/billing/summary")
        open_kinds = {
            item["charge_kind"]
            for item in status_payload["usage"]
            if item["open"] and deployment_a in item["deployment_id"]
        }
        current_rate = float(status_payload["current_spending_rate_usd"])

        # Fill the remaining fifth GPU with a second allocation while the first
        # customer's workspace is stopped. This forces the capacity-balanced
        # CPU/RAM package and proves the no-capacity path before cleanup.
        deployment_b_extra, quote_b_extra = deploy(
            customer_b,
            "phase3c-live-b-extra",
            offer_id,
            "ubuntu-cuda",
            1,
            20,
        )
        ready_b_extra = wait_for_status(
            customer_b, deployment_b_extra, {"READY"}, timeout=300
        )
        stopped_full = wait_for_status(
            customer_a, deployment_a, {"STOPPED"}
        )
        if (
            stopped_full.get("restart_availability", {}).get("compatible")
            is not False
        ):
            raise RuntimeError(
                "stopped instance did not report exhausted compatible capacity"
            )
        status, blocked_start = customer_a.dashboard_write(
            "POST",
            f"/api/v1/instances/{deployment_a}/start",
            {},
            allow_error=True,
        )
        if status != 409:
            raise RuntimeError(
                "start should fail closed while all compatible GPUs are allocated"
            )
        combined_vcpus = int(ready_b["resources"]["vcpus"]) + int(
            ready_b_extra["resources"]["vcpus"]
        )
        combined_memory_mb = int(
            ready_b["resources"]["memory_mb"]
        ) + int(ready_b_extra["resources"]["memory_mb"])

        terminated_b_extra = terminate(customer_b, deployment_b_extra)
        deployment_b_extra = ""
        terminated_b = terminate(customer_b, deployment_b)
        deployment_b = ""

        # With the host empty, deploy the full five-GPU configuration and
        # verify the exact authoritative rate and capacity-balanced resources.
        deployment_b_full, quote_b_full = deploy(
            customer_b,
            "phase3c-live-b-full",
            offer_id,
            "ubuntu-cuda",
            5,
            100,
        )
        if abs(float(quote_b_full["totals"]["per_hour_usd"]) - 1.75) > 0.00000001:
            raise RuntimeError("unexpected five-GPU RTX 4090 hourly quote")
        expected_full_vcpus = (
            int(constraints_five["limits"]["recommended_vcpus_per_gpu"]) * 5
        )
        expected_full_memory = (
            int(constraints_five["limits"]["recommended_memory_gib_per_gpu"])
            * 5
            * 1024
        )
        if int(quote_b_full["configuration"]["vcpus"]) != expected_full_vcpus:
            raise RuntimeError("five-GPU quote did not use capacity-balanced vCPU")
        if int(quote_b_full["configuration"]["memory_mb"]) != expected_full_memory:
            raise RuntimeError("five-GPU quote did not use capacity-balanced RAM")
        ready_b_full = wait_for_status(
            customer_b, deployment_b_full, {"READY"}, timeout=360
        )
        if int(ready_b_full["gpu"]["count"]) != 5:
            raise RuntimeError("full-host deployment did not expose five GPUs")
        stopped_full_again = wait_for_status(
            customer_a, deployment_a, {"STOPPED"}
        )
        if (
            stopped_full_again.get("restart_availability", {}).get("compatible")
            is not False
        ):
            raise RuntimeError(
                "five-GPU full occupancy left a false restart availability"
            )
        status, blocked_full_start = customer_a.dashboard_write(
            "POST",
            f"/api/v1/instances/{deployment_a}/start",
            {},
            allow_error=True,
        )
        if status != 409:
            raise RuntimeError(
                "start should fail while the full five-GPU host is allocated"
            )

        terminated_b_full = terminate(customer_b, deployment_b_full)
        deployment_b_full = ""
        status, start_payload = customer_a.dashboard_write(
            "POST",
            f"/api/v1/instances/{deployment_a}/start",
            {},
        )
        if status not in {200, 202}:
            raise RuntimeError(f"restart request failed: HTTP {status}")
        restarted = wait_for_status(customer_a, deployment_a, {"READY"})
        csrf_restarted = customer_a.open_files_session(deployment_a)
        status, _, after_restart = customer_a.files_request(
            deployment_a,
            csrf_restarted,
            "GET",
            "download?path=%2Fphase3c-retained.bin",
        )
        if status != 200 or hashlib.sha256(after_restart).hexdigest() != original_sha:
            raise RuntimeError("workspace checksum changed after restart")

        terminated_a = terminate(customer_a, deployment_a)
        deployment_a = ""
        evidence["checks"] = {
            "running_upload_sha256": original_sha,
            "stopped_download_sha256": stopped_download_sha,
            "restart_download_matches": True,
            "stopped_upload_sha256": hashlib.sha256(extra).hexdigest(),
            "zip_crc_valid": True,
            "cross_account_instance_status": status_b,
            "start_without_capacity_status": 409,
            "start_without_capacity_error": str(
                blocked_start.get("error")
                or blocked_start.get("message")
                or ""
            ),
            "start_with_full_five_gpu_status": 409,
            "start_with_full_five_gpu_error": str(
                blocked_full_start.get("error")
                or blocked_full_start.get("message")
                or ""
            ),
            "stopped_open_charge_kinds": sorted(open_kinds),
            "current_spending_rate_usd": current_rate,
            "stopped_current_spending_rate_usd": stopped_rate,
            "stopped_open_charge_kinds": sorted(stopped_open_kinds),
            "expected_20gib_storage_only_hourly_usd": 0.00083333,
            "second_customer_gpu_count": 4,
            "second_customer_extra_gpu_count": 1,
            "combined_full_host_vcpus": combined_vcpus,
            "combined_full_host_memory_mb": combined_memory_mb,
            "full_five_gpu_hourly_usd": quote_b_full["totals"]["per_hour_usd"],
            "full_five_gpu_vcpus": quote_b_full["configuration"]["vcpus"],
            "full_five_gpu_memory_mb": quote_b_full["configuration"]["memory_mb"],
            "full_five_gpu_storage_gb": quote_b_full["configuration"]["storage_gib"],
            "full_five_gpu_stopped_hourly_usd": quote_b_full["stopped_totals"]["per_hour_usd"],
            "full_five_gpu_terminated_status": terminated_b_full["status"],
            "first_customer_initial_gpu_count": 1,
            "first_customer_restart_status": restarted["status"],
            "extra_final_status": terminated_b_extra["status"],
            "second_customer_final_status": terminated_b["status"],
            "first_customer_final_status": terminated_a["status"],
        }
        evidence["passed"] = True
    finally:
        cleanup: dict[str, str] = {}
        for label, account, deployment_id in (
            ("a", customer_a, deployment_a),
            ("b", customer_b, deployment_b),
            ("b_extra", customer_b, deployment_b_extra),
            ("b_full", customer_b, deployment_b_full),
        ):
            if deployment_id:
                try:
                    cleanup[label] = terminate(account, deployment_id)["status"]
                except Exception as error:
                    cleanup[label] = f"cleanup_error:{type(error).__name__}"
        evidence["cleanup"] = cleanup
        evidence["finished_at"] = int(time.time())
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(
            json.dumps(evidence, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
    print(json.dumps({"passed": evidence.get("passed"), "output": str(args.output)}, sort_keys=True))
    return 0 if evidence.get("passed") else 1


if __name__ == "__main__":
    raise SystemExit(main())
