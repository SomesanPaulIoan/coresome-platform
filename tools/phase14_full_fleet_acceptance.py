#!/usr/bin/env python3
"""Phase 14 live fleet, lifecycle, billing and isolation acceptance."""

from __future__ import annotations

import argparse
import base64
import hashlib
import io
import json
import os
import re
import secrets
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from decimal import Decimal
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
PUBLIC_ORIGIN = "https://coresome.eu"
PUBLIC_IP = "31.97.46.227"
VPS_HOST = "100.119.169.43"
VPS_KEY = Path.home() / ".ssh/pcg-hostinger-edge-ed25519"
RIG_KEY = Path.home() / ".ssh/pcg-rig-audit-ed25519"
HOSTS = {
    "rig1": ("paul-ioan-somesan-rig-ai-1", "100.121.132.6"),
    "rig2": ("paul-ioan-somesan-rig-ai-2", "100.106.202.56"),
    "rig3": ("paul-ioan-somesan-rig-ai-3", "100.123.210.104"),
    "rig4": ("paul-ioan-somesan-rig-ai-4", "100.80.13.40"),
}
CAPABILITIES = {
    "CHOWN",
    "DAC_OVERRIDE",
    "FOWNER",
    "KILL",
    "SETGID",
    "SETUID",
    "SYS_CHROOT",
    "NET_BIND_SERVICE",
}
PLAN = (
    {"key": "r1-01", "host": "rig1", "offer_model": "RTX 4080 Series", "location": "Bistrița, Romania", "template": "jupyterlab", "vcpus": 8, "memory_mb": 16384},
    {"key": "r1-02", "host": "rig1", "offer_model": "RTX 4080 Series", "location": "Bistrița, Romania", "template": "pytorch-cuda", "vcpus": 8, "memory_mb": 16384},
    {"key": "r1-03", "host": "rig1", "offer_model": "RTX 4080 Series", "location": "Bistrița, Romania", "template": "pytorch-cuda", "vcpus": 8, "memory_mb": 16384},
    {"key": "r1-04", "host": "rig1", "offer_model": "RTX 4080 Series", "location": "Bistrița, Romania", "template": "ubuntu-cuda", "vcpus": 4, "memory_mb": 16384},
    {"key": "r2-01", "host": "rig2", "offer_model": "NVIDIA GeForce RTX 4090", "location": "Bistrița, Romania", "template": "jupyterlab", "vcpus": 8, "memory_mb": 24576},
    {"key": "r2-02", "host": "rig2", "offer_model": "NVIDIA GeForce RTX 4090", "location": "Bistrița, Romania", "template": "pytorch-cuda", "vcpus": 8, "memory_mb": 24576},
    {"key": "r2-03", "host": "rig2", "offer_model": "NVIDIA GeForce RTX 4090", "location": "Bistrița, Romania", "template": "pytorch-cuda", "vcpus": 8, "memory_mb": 24576},
    {"key": "r2-04", "host": "rig2", "offer_model": "NVIDIA GeForce RTX 4090", "location": "Bistrița, Romania", "template": "pytorch-cuda", "vcpus": 8, "memory_mb": 24576},
    {"key": "r2-05", "host": "rig2", "offer_model": "NVIDIA GeForce RTX 4090", "location": "Bistrița, Romania", "template": "ubuntu-cuda", "vcpus": 6, "memory_mb": 10240},
    {"key": "r3-01", "host": "rig3", "offer_model": "NVIDIA GeForce RTX 5080", "location": "Bistrița, Romania", "template": "jupyterlab", "vcpus": 8, "memory_mb": 16384},
    {"key": "r3-02", "host": "rig3", "offer_model": "NVIDIA GeForce RTX 5080", "location": "Bistrița, Romania", "template": "pytorch-cuda", "vcpus": 8, "memory_mb": 16384},
    {"key": "r3-03", "host": "rig3", "offer_model": "NVIDIA GeForce RTX 5080", "location": "Bistrița, Romania", "template": "pytorch-cuda", "vcpus": 8, "memory_mb": 16384},
    {"key": "r3-04", "host": "rig3", "offer_model": "NVIDIA GeForce RTX 5080", "location": "Bistrița, Romania", "template": "pytorch-cuda", "vcpus": 8, "memory_mb": 16384},
    {"key": "r3-05", "host": "rig3", "offer_model": "NVIDIA GeForce RTX 5080", "location": "Bistrița, Romania", "template": "pytorch-cuda", "vcpus": 8, "memory_mb": 16384},
    {"key": "r3-06", "host": "rig3", "offer_model": "NVIDIA GeForce RTX 5080", "location": "Bistrița, Romania", "template": "ubuntu-cuda", "vcpus": 2, "memory_mb": 16384},
    {"key": "r4-01", "host": "rig4", "offer_model": "NVIDIA GeForce RTX 5080", "location": "Năsăud, Romania", "template": "jupyterlab", "vcpus": 8, "memory_mb": 16384},
    {"key": "r4-02", "host": "rig4", "offer_model": "NVIDIA GeForce RTX 5080", "location": "Năsăud, Romania", "template": "pytorch-cuda", "vcpus": 8, "memory_mb": 16384},
    {"key": "r4-03", "host": "rig4", "offer_model": "NVIDIA GeForce RTX 5080", "location": "Năsăud, Romania", "template": "pytorch-cuda", "vcpus": 8, "memory_mb": 16384},
    {"key": "r4-04", "host": "rig4", "offer_model": "NVIDIA GeForce RTX 5080", "location": "Năsăud, Romania", "template": "pytorch-cuda", "vcpus": 8, "memory_mb": 16384},
    {"key": "r4-05", "host": "rig4", "offer_model": "NVIDIA GeForce RTX 5080", "location": "Năsăud, Romania", "template": "pytorch-cuda", "vcpus": 8, "memory_mb": 16384},
)

PYTORCH_WORKLOAD = r'''
import json
import pathlib
import sys
import time

import torch

duration = float(sys.argv[1]) if len(sys.argv) > 1 else 2100.0
a = torch.randn((4096, 4096), device="cuda", dtype=torch.float32)
b = torch.randn((4096, 4096), device="cuda", dtype=torch.float32)
end = time.monotonic() + duration
count = 0
while time.monotonic() < end:
    product = a @ b
    torch.cuda.synchronize()
    count += 1
    if count == 1 or count % 10 == 0:
        pathlib.Path("/workspace/phase14-workload.json").write_text(
            json.dumps({
                "operations": count,
                "runtime": "pytorch",
                "torch": torch.__version__,
                "cuda": torch.version.cuda,
            }),
            encoding="utf-8",
        )
    time.sleep(0.01)
'''

CUDA_WORKLOAD_SOURCE = r'''
#include <cublas_v2.h>
#include <cuda_runtime.h>
#include <stdio.h>
#include <stdlib.h>
#include <time.h>
#include <unistd.h>

int main(int argc, char **argv) {
    int seconds = argc > 1 ? atoi(argv[1]) : 2100;
    const char *status_path = argc > 2 ? argv[2] : NULL;
    const int n = 4096;
    const size_t bytes = (size_t)n * (size_t)n * sizeof(unsigned short);
    void *a = NULL, *b = NULL, *c = NULL;
    cublasHandle_t handle = NULL;
    if (cudaMalloc(&a, bytes) != cudaSuccess ||
        cudaMalloc(&b, bytes) != cudaSuccess ||
        cudaMalloc(&c, bytes) != cudaSuccess) return 2;
    cudaMemset(a, 1, bytes);
    cudaMemset(b, 1, bytes);
    cudaMemset(c, 0, bytes);
    if (cublasCreate(&handle) != CUBLAS_STATUS_SUCCESS) return 3;
    const float alpha = 1.0f;
    const float beta = 0.0f;
    time_t end = time(NULL) + seconds;
    unsigned long long count = 0;
    while (time(NULL) < end) {
        cublasStatus_t status = cublasGemmEx(
            handle, CUBLAS_OP_N, CUBLAS_OP_N, n, n, n,
            &alpha, a, CUDA_R_16F, n, b, CUDA_R_16F, n,
            &beta, c, CUDA_R_16F, n, CUBLAS_COMPUTE_32F,
            CUBLAS_GEMM_DEFAULT_TENSOR_OP);
        if (status != CUBLAS_STATUS_SUCCESS) return 4;
        if (cudaDeviceSynchronize() != cudaSuccess) return 5;
        count += 1;
        if (status_path && (count == 1 || count % 10 == 0)) {
            FILE *file = fopen(status_path, "w");
            if (file) {
                fprintf(file, "{\"operations\":%llu,\"runtime\":\"cuda-cublas\"}\n", count);
                fclose(file);
            }
        }
        usleep(10000);
    }
    printf("{\"operations\":%llu,\"runtime\":\"cuda-cublas\"}\n", count);
    cublasDestroy(handle);
    cudaFree(c);
    cudaFree(b);
    cudaFree(a);
    return 0;
}
'''


class AcceptanceError(RuntimeError):
    pass


def transient_bridge_error(error: BaseException) -> bool:
    message = str(error).lower()
    return any(
        marker in message
        for marker in (
            "failed to fetch",
            "transport failure",
            "timed out",
            "timeout",
            "deadline exceeded",
            "broken pipe",
            "connection reset",
            "connection closed",
        )
    )


class Bridge:
    def __init__(self, base: str, token_file: Path) -> None:
        self.base = base.rstrip("/")
        self.token = token_file.read_text(encoding="utf-8").strip()

    def post(self, path: str, payload: dict[str, Any], timeout: int = 60) -> dict[str, Any]:
        request = urllib.request.Request(
            self.base + path,
            data=json.dumps(payload, separators=(",", ":")).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "X-Bridge-Token": self.token,
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                return json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as error:
            try:
                detail = json.loads(error.read().decode("utf-8"))
            except Exception:
                detail = {}
            raise AcceptanceError(
                f"bridge {path} failed HTTP {error.code}: {detail.get('error', '')}"
            ) from error
        except (urllib.error.URLError, TimeoutError) as error:
            raise AcceptanceError(
                f"bridge {path} transport failure: {type(error).__name__} deadline exceeded"
            ) from error

    def call(
        self,
        method: str,
        path: str,
        body: Any = None,
        *,
        raw: bytes | None = None,
        headers: dict[str, str] | None = None,
        surface: str = "public",
        timeout: int = 60,
    ) -> tuple[int, dict[str, Any], bytes]:
        if raw is not None:
            data = raw
        elif body is not None:
            data = json.dumps(body, separators=(",", ":")).encode("utf-8")
            headers = {"Content-Type": "application/json", **(headers or {})}
        else:
            data = b""
        request_payload = {
            "method": method,
            "path": path,
            "body_base64": base64.b64encode(data).decode("ascii") if data else "",
            "headers": headers or {},
            "surface": surface,
        }
        read_retries = 4 if method.upper() == "GET" else 1
        for attempt in range(read_retries):
            try:
                result = self.post("/request", request_payload, timeout=timeout)
                break
            except AcceptanceError as error:
                transient = "Failed to fetch" in str(error)
                if not transient or attempt + 1 >= read_retries:
                    raise
                time.sleep(1.0 + attempt)
        response = base64.b64decode(result.get("bodyBase64") or "")
        payload: dict[str, Any] = {}
        try:
            parsed = json.loads(response.decode("utf-8"))
            if isinstance(parsed, dict):
                payload = parsed
        except Exception:
            pass
        return int(result["status"]), payload, response

    def dashboard_write(
        self,
        method: str,
        path: str,
        body: dict[str, Any] | None = None,
        *,
        idempotency_key: str | None = None,
        allow_error: bool = False,
        timeout: int = 60,
    ) -> tuple[int, dict[str, Any]]:
        headers = {"Origin": PUBLIC_ORIGIN}
        if idempotency_key:
            headers["Idempotency-Key"] = idempotency_key
        status, payload, _ = self.call(
            method,
            path,
            body if body is not None else {},
            headers=headers,
            timeout=timeout,
        )
        if not allow_error and status not in {200, 201, 202}:
            raise AcceptanceError(
                f"customer API {method} {path} failed HTTP {status} {payload.get('error') or ''}"
            )
        return status, payload

    def consume(self, url: str, expected_prefix: str = "/w/") -> dict[str, Any]:
        return self.post(
            "/consume", {"url": url, "expected_prefix": expected_prefix}, timeout=45
        )

    def open_files_session(self, deployment_id: str) -> str:
        last_error: BaseException | None = None
        for attempt in range(4):
            try:
                status, grant = self.dashboard_write(
                    "POST",
                    f"/api/v1/instances/{urllib.parse.quote(deployment_id)}/workspace/grants",
                    {"tool": "files"},
                    timeout=60,
                )
                if status not in {200, 201} or not grant.get("connect_url"):
                    raise AcceptanceError(
                        f"files grant was not created HTTP {status}: {grant.get('error') or ''}"
                    )
                self.consume(str(grant["connect_url"]))
                status, session, _ = self.call(
                    "GET",
                    f"/w/{urllib.parse.quote(deployment_id)}/files/api/session",
                    timeout=45,
                )
                if status == 200 and session.get("csrf_token"):
                    return str(session["csrf_token"])
                last_error = AcceptanceError(f"files session failed HTTP {status}")
            except AcceptanceError as error:
                if not transient_bridge_error(error):
                    raise
                last_error = error
            if attempt < 3:
                time.sleep(1 + attempt)
        raise AcceptanceError(
            f"files session unavailable after retries: {last_error or 'unknown error'}"
        )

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
    ) -> tuple[int, dict[str, Any], bytes]:
        return self.call(
            method,
            f"/w/{urllib.parse.quote(deployment_id)}/files/api/{operation}",
            body=body,
            raw=raw,
            headers={"Origin": PUBLIC_ORIGIN, "X-Coresome-CSRF": csrf, **(headers or {})},
        )

    def upload_file(
        self, deployment_id: str, csrf: str, path: str, content: bytes
    ) -> None:
        last_error: BaseException | None = None
        for attempt in range(4):
            upload_id = secrets.token_hex(16)
            try:
                status, initialized, _ = self.files_request(
                    deployment_id,
                    csrf,
                    "POST",
                    "uploads/init",
                    body={
                        "upload_id": upload_id,
                        "path": path,
                        "size": len(content),
                    },
                )
                if status not in {200, 201}:
                    detail = initialized.get("error") or initialized.get("message") or ""
                    if status not in {409, 425, 429, 500, 502, 503, 504}:
                        raise AcceptanceError(
                            f"file upload initialization failed HTTP {status}: {detail}"
                        )
                    last_error = AcceptanceError(
                        f"file upload initialization failed HTTP {status}: {detail}"
                    )
                elif int(initialized.get("offset") or 0) != 0:
                    last_error = AcceptanceError("file upload initialization returned a nonzero offset")
                else:
                    query = urllib.parse.urlencode(
                        {
                            "path": path,
                            "offset": 0,
                            "size": len(content),
                            "final": "true",
                            "sha256": hashlib.sha256(content).hexdigest(),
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
                    if status == 200 and result.get("finalized"):
                        return
                    detail = result.get("error") or result.get("message") or ""
                    last_error = AcceptanceError(
                        f"file upload did not finalize HTTP {status}: {detail}"
                    )
                # A response can be lost after the final chunk committed.
                check_status, _, downloaded = self.files_request(
                    deployment_id,
                    csrf,
                    "GET",
                    "download?" + urllib.parse.urlencode({"path": path}),
                )
                if check_status == 200 and downloaded == content:
                    return
            except AcceptanceError as error:
                if not transient_bridge_error(error):
                    raise
                last_error = error
            if attempt < 3:
                time.sleep(1 + attempt)
        raise AcceptanceError(
            f"file upload failed after retries: {last_error or 'unknown error'}"
        )


def run(
    args: list[str],
    *,
    input_text: str | None = None,
    timeout: float = 60,
    check: bool = False,
) -> subprocess.CompletedProcess[str]:
    process = subprocess.Popen(
        args,
        stdin=subprocess.PIPE if input_text is not None else subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
        start_new_session=True,
    )
    try:
        stdout, stderr = process.communicate(
            input=input_text, timeout=timeout
        )
    except subprocess.TimeoutExpired:
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        try:
            stdout, stderr = process.communicate(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()
            stdout, stderr = process.communicate()
        raise subprocess.TimeoutExpired(
            args, timeout, output=stdout, stderr=stderr
        )
    completed = subprocess.CompletedProcess(
        args, process.returncode, stdout, stderr
    )
    if check and completed.returncode != 0:
        raise AcceptanceError(
            f"command failed ({completed.returncode}): {completed.stderr[-300:]}"
        )
    return completed


def ssh_argv(key: Path, user: str, host: str, command: str) -> list[str]:
    return [
        "ssh",
        "-F",
        "/dev/null",
        "-i",
        str(key),
        "-o",
        "IdentitiesOnly=yes",
        "-o",
        "BatchMode=yes",
        "-o",
        "StrictHostKeyChecking=yes",
        "-o",
        f"UserKnownHostsFile={Path.home() / '.ssh/known_hosts'}",
        f"{user}@{host}",
        command,
    ]


def host_python(host_id: str, code: str, args: list[str] | None = None, timeout: int = 60) -> Any:
    argv = ["python3", "-", *(args or [])]
    last_error = ""
    for attempt in range(3):
        if host_id == "rig2":
            completed = run(argv, input_text=code, timeout=timeout)
        else:
            user, host = HOSTS[host_id]
            completed = run(
                ssh_argv(RIG_KEY, user, host, shlex.join(argv)),
                input_text=code,
                timeout=timeout,
            )
        if completed.returncode == 0:
            try:
                return json.loads(completed.stdout.strip())
            except json.JSONDecodeError as error:
                last_error = f"invalid probe JSON: {error}"
        else:
            last_error = completed.stderr[-300:]
        if attempt < 2:
            time.sleep(1 + attempt)
    raise AcceptanceError(f"{host_id} probe failed: {last_error}")


def vps_python(code: str, args: list[str] | None = None, timeout: int = 60) -> Any:
    completed = run(
        ssh_argv(VPS_KEY, "root", VPS_HOST, shlex.join(["python3", "-", *(args or [])])),
        input_text=code,
        timeout=timeout,
    )
    if completed.returncode != 0:
        raise AcceptanceError(f"VPS probe failed: {completed.stderr[-300:]}")
    return json.loads(completed.stdout.strip())


def control_state(instance_ids: list[str] | None = None) -> dict[str, Any]:
    payload = base64.b64encode(json.dumps(instance_ids or []).encode()).decode()
    return vps_python(
        r'''
import base64, json, sys
from pathlib import Path
import psycopg
from psycopg.rows import dict_row
ids = json.loads(base64.b64decode(sys.argv[1]))
dsn = Path('/etc/coresome/postgres.dsn').read_text().strip()
commercial_dsn = Path('/etc/coresome-commercial/postgres.dsn').read_text().strip()
with psycopg.connect(commercial_dsn, autocommit=True, row_factory=dict_row) as cc:
    commercial_rows = [dict(row) for row in cc.execute(
        "select id, infra_instance_id from deployments where id = ANY(%s) order by id",
        (ids,),
    ).fetchall()] if ids else []
infra_to_commercial = {str(row['infra_instance_id']): str(row['id']) for row in commercial_rows}
infra_ids = list(infra_to_commercial)
with psycopg.connect(dsn, autocommit=True, row_factory=dict_row) as c:
    raw_claims = [dict(row) for row in c.execute(
        "select gpu_uuid, instance_id, allocation_id from gpu_claims order by gpu_uuid"
    ).fetchall()]
    claims = [
        {**row, 'instance_id': infra_to_commercial.get(str(row['instance_id']), row['instance_id'])}
        for row in raw_claims
    ]
    hosts = [dict(row) for row in c.execute(
        "select host_id, status, agent_version, last_seen, scheduling_enabled, operator_state, usable_vcpus, usable_memory_mb, usable_disk_gb, storage_uncommitted_bytes, memory_available_mb, cpu_load_1m from hosts order by host_id"
    ).fetchall()]
    gpus = [dict(row) for row in c.execute(
        "select gpu_uuid, host_id, state, mining_active from gpus order by gpu_uuid"
    ).fetchall()]
    instances = []
    if infra_ids:
        instances = [dict(row) for row in c.execute(
            "select id, host_id, status, container_name, gpu_count, vcpus, memory_mb, storage_bytes, ssh_port from instances where id = ANY(%s) order by id",
            (infra_ids,),
        ).fetchall()]
        for row in instances:
            row['infra_instance_id'] = row['id']
            row['id'] = infra_to_commercial.get(str(row['id']), row['id'])
    active = int(c.execute(
        "select count(*) as total from instances where status not in ('FAILED','TERMINATED')"
    ).fetchone()["total"])
print(json.dumps({'claims': claims, 'hosts': hosts, 'gpus': gpus, 'instances': instances, 'active_instances': active}))
''',
        [payload],
        timeout=45,
    )


def fleet_health(host_id: str) -> dict[str, Any]:
    return host_python(
        host_id,
        r'''
import json, os, subprocess
from pathlib import Path
def run(args, timeout=20):
    p=subprocess.run(args,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,text=True,timeout=timeout)
    return p.stdout.strip()
gpu_rows=[]
for line in run(['nvidia-smi','--query-gpu=uuid,name,utilization.gpu,memory.used,memory.total,power.draw,power.limit,temperature.gpu','--format=csv,noheader,nounits']).splitlines():
    parts=[x.strip() for x in line.split(',')]
    if len(parts)==8:
        gpu_rows.append({'uuid':parts[0],'name':parts[1],'utilization':float(parts[2]),'memory_used':float(parts[3]),'memory_total':float(parts[4]),'power_draw':float(parts[5]),'power_limit':float(parts[6]),'temperature':float(parts[7])})
instances=[]
for line in run(['sudo','-n','docker','ps','-a','--filter','label=coresome.kind=instance','--format','{{.ID}}|{{.Names}}|{{.Status}}']).splitlines():
    p=line.split('|',2)
    if len(p)==3: instances.append({'id':p[0],'name':p[1],'status':p[2]})
miners={}
for line in run(['sudo','-n','docker','ps','--format','{{.ID}}|{{.Names}}']).splitlines():
    p=line.split('|',1)
    if len(p)==2 and p[1].startswith('coresome-pearl-'): miners[p[1]]=p[0]
monitor=[]
try:
    raw=run(['sudo','-n','cat','/run/coresome/gpu-status.json'])
    parsed=json.loads(raw)
    monitor=[{k:item.get(k) for k in ('uuid','accepted','last_accepted_at','container','service_active','healthy')} for item in parsed.get('gpus',[])]
except Exception:
    monitor=[]
xids=sum('NVRM: Xid' in line for line in run(['sudo','-n','journalctl','-k','-b','--no-pager'],60).splitlines())
mem={}
for line in Path('/proc/meminfo').read_text().splitlines():
    key,value=line.split(':',1); mem[key]=int(value.strip().split()[0])*1024
stats=os.statvfs('/')
print(json.dumps({'gpus':gpu_rows,'customer_containers':instances,'miners':miners,'monitor_gpus':monitor,'xid_count':xids,'load1':float(Path('/proc/loadavg').read_text().split()[0]),'memory_total_bytes':mem.get('MemTotal',0),'memory_available_bytes':mem.get('MemAvailable',0),'disk_free_bytes':stats.f_bavail*stats.f_frsize,'disk_total_bytes':stats.f_blocks*stats.f_frsize}))
''',
        timeout=70,
    )


def all_fleet_health() -> dict[str, Any]:
    with ThreadPoolExecutor(max_workers=4) as pool:
        futures = {pool.submit(fleet_health, host): host for host in HOSTS}
        return {futures[future]: future.result() for future in as_completed(futures)}


def baseline_miners() -> dict[str, dict[str, str]]:
    health = all_fleet_health()
    result = {host: data["miners"] for host, data in health.items()}
    counts = {host: len(items) for host, items in result.items()}
    if counts != {"rig1": 4, "rig2": 5, "rig3": 6, "rig4": 5}:
        raise AcceptanceError(f"unexpected baseline miner counts: {counts}")
    wrong_limits = {
        host: sorted(
            {
                f"{float(gpu['power_limit']):.2f}"
                for gpu in data["gpus"]
                if abs(float(gpu["power_limit"]) - 320.0) > 0.01
            }
        )
        for host, data in health.items()
    }
    wrong_limits = {host: values for host, values in wrong_limits.items() if values}
    if wrong_limits:
        raise AcceptanceError(
            f"baseline GPU power limit drift detected before allocation: {wrong_limits}"
        )
    return result


def wait_status(
    bridge: Bridge,
    deployment_id: str,
    wanted: set[str],
    *,
    timeout: float = 300,
) -> dict[str, Any]:
    deadline = time.monotonic() + timeout
    last: dict[str, Any] = {}
    while time.monotonic() < deadline:
        status, last, _ = bridge.call(
            "GET", f"/api/v1/instances/{urllib.parse.quote(deployment_id)}"
        )
        if status != 200:
            raise AcceptanceError(f"instance poll failed HTTP {status}")
        if last.get("status") in wanted:
            return last
        if last.get("status") in {"FAILED", "TERMINATED"} and "FAILED" not in wanted and "TERMINATED" not in wanted:
            raise AcceptanceError(
                f"instance entered {last.get('status')}: {last.get('status_reason')}"
            )
        time.sleep(1)
    raise TimeoutError(f"instance did not reach {sorted(wanted)}: {last.get('status')}")


def wait_all_ready(bridge: Bridge, deployment_ids: list[str], timeout: float = 420) -> dict[str, dict[str, Any]]:
    deadline = time.monotonic() + timeout
    last: dict[str, dict[str, Any]] = {}
    while time.monotonic() < deadline:
        status, payload, _ = bridge.call("GET", "/api/v1/instances")
        if status != 200:
            raise AcceptanceError(f"instance list failed HTTP {status}")
        by_id = {item["id"]: item for item in payload.get("instances") or []}
        last = {instance_id: by_id.get(instance_id, {}) for instance_id in deployment_ids}
        failed = [
            (instance_id, item.get("status"), item.get("status_reason"))
            for instance_id, item in last.items()
            if item.get("status") in {"FAILED", "TERMINATED"}
        ]
        if failed:
            raise AcceptanceError(f"deployment failed while waiting: {failed}")
        if all(item.get("status") == "READY" for item in last.values()):
            return last
        time.sleep(2)
    raise TimeoutError(
        "instances did not all reach READY: "
        + ", ".join(f"{key}={value.get('status')}" for key, value in last.items())
    )


def restart_instance(bridge: Bridge, deployment_id: str, timeout: int = 300) -> dict[str, Any]:
    status, _ = bridge.dashboard_write(
        "POST",
        f"/api/v1/instances/{urllib.parse.quote(deployment_id)}/restart",
        {},
    )
    if status not in {200, 202}:
        raise AcceptanceError(f"restart failed HTTP {status}")
    deadline = time.monotonic() + timeout
    saw_transition = False
    last: dict[str, Any] = {}
    while time.monotonic() < deadline:
        status, last, _ = bridge.call(
            "GET", f"/api/v1/instances/{urllib.parse.quote(deployment_id)}"
        )
        if status != 200:
            raise AcceptanceError("restart status poll failed")
        current = last.get("status")
        if current != "READY":
            saw_transition = True
        if saw_transition and current == "READY":
            return last
        if current in {"FAILED", "TERMINATED"}:
            raise AcceptanceError(f"restart entered {current}")
        time.sleep(1)
    raise TimeoutError(f"restart did not return READY; last={last.get('status')}")


def current_offers(bridge: Bridge) -> list[dict[str, Any]]:
    status, payload, _ = bridge.call("GET", "/api/v1/public/offers")
    if status != 200:
        raise AcceptanceError(f"offers unavailable HTTP {status}")
    return list(payload.get("offers") or [])


def offer_for(spec: dict[str, Any], offers: list[dict[str, Any]]) -> dict[str, Any]:
    offer = next(
        (
            item
            for item in offers
            if item.get("model") == spec["offer_model"]
            and item.get("location") == spec["location"]
        ),
        None,
    )
    if offer is None:
        raise AcceptanceError(f"offer missing for {spec['key']}")
    return offer


def quote_spec(bridge: Bridge, spec: dict[str, Any], offer: dict[str, Any]) -> dict[str, Any]:
    query = urllib.parse.urlencode(
        {
            "offer_id": offer["id"],
            "template_id": spec["template"],
            "gpu_count": 1,
            "storage_gb": 20,
            "vcpus": spec["vcpus"],
            "memory_mb": spec["memory_mb"],
        }
    )
    status, payload, _ = bridge.call("GET", f"/api/v1/public/pricing/quote?{query}")
    if status != 200:
        raise AcceptanceError(
            f"quote failed for {spec['key']}: HTTP {status} {payload.get('error')}"
        )
    if int(payload["configuration"]["vcpus"]) != int(spec["vcpus"]):
        raise AcceptanceError("quote vCPU differs from plan")
    if int(payload["configuration"]["memory_mb"]) != int(spec["memory_mb"]):
        raise AcceptanceError("quote memory differs from plan")
    return payload


def deploy_spec(
    bridge: Bridge,
    spec: dict[str, Any],
    offer: dict[str, Any],
    ssh_key_id: str,
    *,
    priced: dict[str, Any] | None = None,
) -> dict[str, Any]:
    priced = priced if priced is not None else quote_spec(bridge, spec, offer)
    idempotency_key = f"phase14-live-{spec['key']}-{secrets.token_hex(10)}"
    payload: dict[str, Any] = {}
    for attempt in range(3):
        try:
            status, payload = bridge.dashboard_write(
                "POST",
                "/api/v1/instances",
                {
                    "name": f"phase14-{spec['key']}",
                    "offer_id": offer["id"],
                    "template_id": spec["template"],
                    "gpu_count": 1,
                    "storage_gb": 20,
                    "vcpus": spec["vcpus"],
                    "memory_mb": spec["memory_mb"],
                    "expected_vcpus": spec["vcpus"],
                    "expected_memory_mb": spec["memory_mb"],
                    "ssh_key_id": ssh_key_id,
                    "expected_pricing_version": priced["pricing_version"],
                    "expected_policy_version": priced["policy_version"],
                    "expected_hourly_usd": priced["totals"]["per_hour_usd"],
                    "env": {},
                },
                idempotency_key=idempotency_key,
                timeout=45,
            )
            break
        except AcceptanceError as error:
            message = str(error).lower()
            transient = any(
                marker in message
                for marker in (
                    "failed to fetch",
                    "transport failure",
                    "fetch timeout",
                    "timed out",
                    "timeout",
                    "aborted",
                    "deadline exceeded",
                )
            )
            if not transient or attempt == 2:
                raise
            time.sleep(2 * (attempt + 1))
    if status not in {200, 202}:
        raise AcceptanceError(f"deploy {spec['key']} failed HTTP {status}")
    return {
        "deployment_id": str(payload["id"]),
        "expected_hourly_usd": float(priced["totals"]["per_hour_usd"]),
        "vcpus": int(priced["configuration"]["vcpus"]),
        "memory_mb": int(priced["configuration"]["memory_mb"]),
    }


def terminate_instance(bridge: Bridge, deployment_id: str) -> dict[str, Any]:
    request_termination(bridge, deployment_id)
    return wait_status(bridge, deployment_id, {"TERMINATED", "FAILED"})


def request_termination(bridge: Bridge, deployment_id: str) -> int:
    last_error: BaseException | None = None
    for attempt in range(5):
        try:
            status, payload = bridge.dashboard_write(
                "POST",
                f"/api/v1/instances/{urllib.parse.quote(deployment_id)}/terminate",
                {"acknowledge_data_loss": True},
                allow_error=True,
                timeout=45,
            )
            if status not in {200, 202, 409}:
                raise AcceptanceError(f"terminate failed HTTP {status}")
            return status
        except BaseException as error:
            last_error = error
            if attempt < 4:
                time.sleep(2 * (attempt + 1))
    assert last_error is not None
    raise AcceptanceError(
        f"termination request failed after retries: {type(last_error).__name__}"
    ) from last_error


def terminate_many(
    bridge: Bridge,
    deployment_ids: list[str],
    *,
    timeout: float = 900,
    allow_failed: bool = False,
) -> dict[str, dict[str, Any]]:
    if not deployment_ids:
        return {}
    wanted = set(deployment_ids)
    deadline = time.monotonic() + timeout
    last: dict[str, dict[str, Any]] = {}
    request_errors: dict[str, BaseException] = {}
    requested: set[str] = set()
    while time.monotonic() < deadline:
        status, payload, _ = bridge.call("GET", "/api/v1/instances", timeout=45)
        if status != 200:
            raise AcceptanceError(f"termination list failed HTTP {status}")
        last = {
            str(item["id"]): item
            for item in payload.get("instances") or []
            if str(item.get("id")) in wanted
        }
        failed = [item for item in last.values() if item.get("status") == "FAILED"]
        if failed and not allow_failed:
            raise AcceptanceError("termination transitioned an instance to FAILED")
        terminal = {"TERMINATED"}
        if allow_failed:
            terminal.add("FAILED")
        if len(last) == len(wanted) and all(
            item.get("status") in terminal for item in last.values()
        ):
            return last
        # Do not assume a request whose response was lost did not commit. Poll
        # first and only reissue for instances that have not entered the
        # authoritative TERMINATING/terminal path.
        to_request = [
            deployment_id
            for deployment_id in sorted(wanted)
            if deployment_id not in requested
            and str(last.get(deployment_id, {}).get("status") or "")
            not in {"TERMINATING", *terminal}
        ]
        if to_request:
            with ThreadPoolExecutor(max_workers=min(8, len(to_request))) as pool:
                futures = {
                    pool.submit(request_termination, bridge, deployment_id): deployment_id
                    for deployment_id in to_request
                }
                for future in as_completed(futures):
                    deployment_id = futures[future]
                    try:
                        future.result()
                        requested.add(deployment_id)
                        request_errors.pop(deployment_id, None)
                    except BaseException as error:
                        request_errors[deployment_id] = error
        time.sleep(2)
    detail = ", ".join(
        f"{deployment_id}={type(error).__name__}"
        for deployment_id, error in sorted(request_errors.items())
    )
    raise TimeoutError(
        f"instances did not terminate: {sorted(wanted)}" + (f" ({detail})" if detail else "")
    )


def billing_summary(bridge: Bridge) -> dict[str, Any]:
    status, payload, _ = bridge.call("GET", "/api/v1/billing/summary")
    if status != 200:
        raise AcceptanceError(f"billing summary unavailable HTTP {status}")
    return payload


def register_ssh_key(bridge: Bridge, directory: Path) -> tuple[Path, dict[str, Any]]:
    key = directory / "phase14_acceptance_ed25519"
    completed = run(
        [
            "ssh-keygen",
            "-q",
            "-t",
            "ed25519",
            "-N",
            "",
            "-C",
            "phase14-owner-acceptance",
            "-f",
            str(key),
        ],
        check=True,
    )
    public_key = Path(str(key) + ".pub").read_text(encoding="utf-8").strip()
    status, payload = bridge.dashboard_write(
        "POST",
        "/api/v1/account/ssh-keys",
        {"name": "Phase 14 temporary acceptance", "public_key": public_key},
    )
    if status != 201:
        raise AcceptanceError(f"SSH key registration failed HTTP {status}")
    return key, payload


def revoke_ssh_key(bridge: Bridge, key_id: str) -> None:
    status, payload = bridge.dashboard_write(
        "DELETE", f"/api/v1/account/ssh-keys/{urllib.parse.quote(key_id)}", allow_error=True
    )
    if status != 200 or not payload.get("revoked"):
        raise AcceptanceError(f"SSH key revocation failed HTTP {status}")


def mapping_for(instance_ids: list[str]) -> dict[str, Any]:
    state = control_state(instance_ids)
    claims_by_instance: dict[str, list[str]] = {instance_id: [] for instance_id in instance_ids}
    for claim in state["claims"]:
        if claim["instance_id"] in claims_by_instance:
            claims_by_instance[claim["instance_id"]].append(claim["gpu_uuid"])
    mappings: dict[str, Any] = {}
    for row in state["instances"]:
        instance_id = row["id"]
        claimed = sorted(claims_by_instance.get(instance_id, []))
        if len(claimed) != int(row["gpu_count"]):
            raise AcceptanceError(f"GPU mapping mismatch for {instance_id}")
        mappings[instance_id] = {**row, "gpu_uuids": claimed}
    if len(mappings) != len(instance_ids):
        raise AcceptanceError("control plane is missing acceptance deployments")
    return {"state": state, "mappings": mappings}


def scan_public_ssh_host(ready: dict[str, Any], known_hosts: Path) -> str:
    ssh = ready.get("ssh") or {}
    if not ssh.get("available"):
        raise AcceptanceError(f"public SSH unavailable: {ssh.get('reason')}")
    port = int(ssh["port"])
    scanned = ""
    for attempt in range(4):
        completed = run(
            ["ssh-keyscan", "-4", "-T", "8", "-p", str(port), PUBLIC_IP],
            timeout=20,
        )
        if completed.returncode == 0 and "ssh-ed25519" in completed.stdout:
            scanned = completed.stdout
            break
        if attempt < 3:
            time.sleep(1 + attempt)
    if not scanned:
        raise AcceptanceError("public SSH host key scan failed")
    known_hosts.write_text(scanned, encoding="utf-8")
    os.chmod(known_hosts, 0o600)
    fingerprint = run(["ssh-keygen", "-lf", str(known_hosts), "-E", "sha256"], timeout=10)
    if fingerprint.returncode != 0:
        raise AcceptanceError("public SSH host key fingerprint failed")
    observed = fingerprint.stdout.split()[1]
    expected = str(ssh.get("host_key_fingerprint") or "")
    if expected and observed != expected:
        raise AcceptanceError("public SSH gateway host key does not match API")
    return observed


def ssh_instance(
    key: Path,
    known_hosts: Path,
    ready: dict[str, Any],
    command: str,
    *,
    timeout: int = 90,
    attempts: int = 6,
) -> subprocess.CompletedProcess[str]:
    ssh = ready.get("ssh") or {}
    if not ssh.get("available"):
        raise AcceptanceError(f"public SSH unavailable: {ssh.get('reason')}")
    args = [
        "ssh",
        "-F",
        "/dev/null",
        "-4",
        "-i",
        str(key),
        "-o",
        "BatchMode=yes",
        "-o",
        "IdentitiesOnly=yes",
        "-o",
        "PreferredAuthentications=publickey",
        "-o",
        "PasswordAuthentication=no",
        "-o",
        "KbdInteractiveAuthentication=no",
        "-o",
        "StrictHostKeyChecking=yes",
        "-o",
        f"UserKnownHostsFile={known_hosts}",
        "-o",
        "GlobalKnownHostsFile=/dev/null",
        "-o",
        "ConnectTimeout=15",
        "-o",
        "ServerAliveInterval=10",
        "-o",
        "ServerAliveCountMax=3",
        "-p",
        str(ssh["port"]),
        f"{ssh['route']}@{PUBLIC_IP}",
        command,
    ]
    last: subprocess.CompletedProcess[str] | None = None
    for attempt in range(max(1, attempts)):
        completed = run(args, timeout=timeout)
        if completed.returncode == 0:
            return completed
        last = completed
        transient = any(
            text in completed.stderr
            for text in (
                "closed by remote host",
                "Connection reset",
                "Connection timed out",
                "backend",
            )
        )
        if not transient or attempt + 1 >= attempts:
            break
        time.sleep(2 * (attempt + 1))
    assert last is not None
    raise AcceptanceError(
        f"public SSH command failed rc={last.returncode}: {last.stderr[-300:]}"
    )


def verify_ssh_workload(
    key: Path,
    known_hosts: Path,
    ready: dict[str, Any],
    expected_uuid: str,
    *,
    require_torch: bool = True,
    attempts: int = 6,
) -> dict[str, Any]:
    if require_torch:
        code = r'''
import json, os, re, subprocess
from pathlib import Path
import torch
raw = subprocess.check_output(['nvidia-smi', '-L'], text=True)
uuids = re.findall(r'GPU-[0-9a-f-]+', raw)
assert len(uuids) == 1, uuids
assert torch.cuda.is_available()
assert torch.cuda.device_count() == 1
x = torch.ones((512, 512), device='cuda', dtype=torch.float16)
y = x @ x
torch.cuda.synchronize()
cpu_max = Path('/sys/fs/cgroup/cpu.max').read_text().strip() if Path('/sys/fs/cgroup/cpu.max').exists() else ''
memory_max = Path('/sys/fs/cgroup/memory.max').read_text().strip() if Path('/sys/fs/cgroup/memory.max').exists() else ''
print(json.dumps({
  'device_uuids': uuids,
  'device_count': torch.cuda.device_count(),
  'torch_version': torch.__version__,
  'torch_cuda': torch.version.cuda,
  'matrix_value': float(y[0, 0]),
  'memory_reserved_mib': float(torch.cuda.memory_reserved(0) / 1024 / 1024),
  'cpu_max': cpu_max,
  'memory_max': memory_max,
}))
'''
    else:
        code = r'''
import json, os, re, subprocess
from pathlib import Path

CUDA_SOURCE = __CUDA_SOURCE__
raw = subprocess.check_output(['nvidia-smi', '-L'], text=True)
uuids = re.findall(r'GPU-[0-9a-f-]+', raw)
assert len(uuids) == 1, uuids
source = Path('/workspace/.phase14-cuda-verify.cu')
binary = Path('/workspace/.phase14-cuda-verify')
source.write_text(CUDA_SOURCE, encoding='utf-8')
build = subprocess.run(
    ['/usr/local/cuda/bin/nvcc', '-O2', '-Wno-deprecated-gpu-targets',
     '-o', str(binary), str(source), '-lcublas'],
    capture_output=True, text=True, timeout=90,
)
assert build.returncode == 0, build.stderr[-1000:]
try:
    completed = subprocess.run(
        [str(binary), '2', '/tmp/phase14-cuda-verify.json'],
        capture_output=True, text=True, timeout=45,
    )
finally:
    for cleanup_path in (source, binary, Path('/tmp/phase14-cuda-verify.json')):
        cleanup_path.unlink(missing_ok=True)
assert completed.returncode == 0, completed.stderr[-1000:]
cuda = json.loads(completed.stdout.strip().splitlines()[-1])
assert int(cuda.get('operations') or 0) >= 1
cpu_max = Path('/sys/fs/cgroup/cpu.max').read_text().strip() if Path('/sys/fs/cgroup/cpu.max').exists() else ''
memory_max = Path('/sys/fs/cgroup/memory.max').read_text().strip() if Path('/sys/fs/cgroup/memory.max').exists() else ''
print(json.dumps({
  'device_uuids': uuids,
  'device_count': 1,
  'torch_version': None,
  'torch_cuda': None,
  'matrix_value': None,
  'cuda_workload_ok': True,
  'cuda_operations': int(cuda['operations']),
  'cuda_toolkit': subprocess.check_output(['/usr/local/cuda/bin/nvcc', '--version'], text=True).splitlines()[-1],
  'cpu_max': cpu_max,
  'memory_max': memory_max,
}))
'''
        code = code.replace("__CUDA_SOURCE__", repr(CUDA_WORKLOAD_SOURCE))
    completed = ssh_instance(
        key,
        known_hosts,
        ready,
        "python3 -c " + shlex.quote(code),
        timeout=120,
        attempts=attempts,
    )
    result = json.loads(completed.stdout.strip().splitlines()[-1])
    if result["device_uuids"] != [expected_uuid] or result["device_count"] != 1:
        raise AcceptanceError("public SSH exposed unexpected CUDA devices")
    if require_torch:
        if abs(result["matrix_value"] - 512.0) > 0.01:
            raise AcceptanceError("PyTorch CUDA workload returned an unexpected result")
    elif not result.get("cuda_workload_ok") or int(result.get("cuda_operations") or 0) < 1:
        raise AcceptanceError("CUDA toolkit workload did not complete")
    return result


def wait_external_monitor_idle(*, timeout: float = 90) -> float:
    """Return immediately after one fresh Rig 2 monitor cycle finishes.

    The public gateway allows eight connections per source IP. The independent
    monitor runs on Rig 2 and opens one public-SSH probe there, so launching the
    eight-session client burst while that probe is active would be a ninth
    connection from one source. Waiting for a fresh full monitor cycle to finish
    gives the burst nearly a minute before the next same-source probe.
    """
    if shutil.which("systemctl") is None:
        return 0.0
    started = time.monotonic()
    deadline = started + timeout
    saw_active = False
    while time.monotonic() < deadline:
        state = run(
            ["systemctl", "is-active", "coresome-external-monitor.service"],
            timeout=10,
        ).stdout.strip()
        if state in {"active", "activating", "reloading"}:
            saw_active = True
        elif saw_active and state in {"inactive", "failed"}:
            return round(time.monotonic() - started, 3)
        time.sleep(0.5)
    raise TimeoutError("external monitor did not complete a fresh cycle for the SSH burst")


def inspect_host_instances(host_id: str, items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    payload = base64.b64encode(json.dumps(items).encode()).decode()
    return host_python(
        host_id,
        r'''
import base64, json, subprocess, sys
items = json.loads(base64.b64decode(sys.argv[1]))
def run(args):
    p=subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=30)
    if p.returncode != 0: raise RuntimeError(p.stderr[-200:])
    return p.stdout
results=[]
for item in items:
    data=json.loads(run(['sudo','-n','docker','inspect',item['container_name']]))[0]
    config=data.get('Config') or {}; host=data.get('HostConfig') or {}
    labels=config.get('Labels') or {}
    env=dict(part.split('=',1) for part in config.get('Env') or [] if '=' in part)
    mounts=[]
    for mount in data.get('Mounts') or []:
        source=str(mount.get('Source') or '')
        mounts.append({
          'destination': mount.get('Destination'), 'type': mount.get('Type'),
          'rw': bool(mount.get('RW')),
          'host_management_source': source in {'/var/run/docker.sock','/','/etc/coresome','/etc/coresome-commercial','/etc/coresome-agent'},
        })
    results.append({
      'instance_id':item['instance_id'], 'container_id':data.get('Id'), 'container_name':data.get('Name'),
      'image_id':data.get('Image'), 'state_status':(data.get('State') or {}).get('Status'),
      'runtime':host.get('Runtime'), 'privileged':bool(host.get('Privileged')),
      'readonly_root':bool(host.get('ReadonlyRootfs')), 'ipc_mode':host.get('IpcMode'),
      'cgroupns_mode':host.get('CgroupnsMode'), 'pid_mode':host.get('PidMode'),
      'userns_mode':host.get('UsernsMode'), 'uts_mode':host.get('UTSMode'),
      'network_mode':host.get('NetworkMode'), 'memory':host.get('Memory'),
      'memory_swap':host.get('MemorySwap'), 'nano_cpus':host.get('NanoCpus'),
      'pids_limit':host.get('PidsLimit'), 'oom_score_adj':host.get('OomScoreAdj'),
      'cap_add':host.get('CapAdd') or [], 'cap_drop':host.get('CapDrop') or [],
      'security_opt':host.get('SecurityOpt') or [], 'tmpfs':host.get('Tmpfs') or {},
      'devices':host.get('Devices') or [], 'device_requests':host.get('DeviceRequests') or [],
      'mounts':mounts,
      'labels':{k:labels.get(k) for k in ('coresome.kind','coresome.instance.id','coresome.gpu.uuids','coresome.image.id','coresome.security.profile')},
      'env':{k:env.get(k) for k in ('NVIDIA_VISIBLE_DEVICES','USE_HUB_KERNELS','LD_PRELOAD','LD_LIBRARY_PATH','LD_AUDIT') if k in env},
    })
print(json.dumps(results))
''',
        [payload],
        timeout=90,
    )


def validate_container_policy(
    inspected: dict[str, Any], expected_uuid: str, vcpus: int, memory_mb: int
) -> None:
    if inspected.get("runtime") != "runc" or inspected.get("privileged"):
        raise AcceptanceError("container runtime or privilege policy drifted")
    if not inspected.get("readonly_root"):
        raise AcceptanceError("container root is writable")
    if inspected.get("ipc_mode") != "private" or inspected.get("cgroupns_mode") != "private":
        raise AcceptanceError("container IPC or cgroup namespace is not private")
    for field in ("pid_mode", "userns_mode", "uts_mode"):
        if inspected.get(field) == "host":
            raise AcceptanceError(f"container {field} uses the host namespace")
    if inspected.get("network_mode") == "host":
        raise AcceptanceError("container uses host networking")
    if int(inspected.get("memory") or 0) != memory_mb * 1024 * 1024:
        raise AcceptanceError("container memory limit mismatch")
    if int(inspected.get("memory_swap") or 0) != memory_mb * 1024 * 1024:
        raise AcceptanceError("container swap limit mismatch")
    if int(inspected.get("nano_cpus") or 0) != vcpus * 1_000_000_000:
        raise AcceptanceError("container CPU limit mismatch")
    if int(inspected.get("pids_limit") or 0) != 512 or int(inspected.get("oom_score_adj") or 0) != 500:
        raise AcceptanceError("container PID or OOM policy mismatch")
    caps = {str(item).removeprefix("CAP_") for item in inspected.get("cap_add") or []}
    if caps != CAPABILITIES:
        raise AcceptanceError(f"container capabilities drifted: {sorted(caps)}")
    security = set(inspected.get("security_opt") or [])
    if not {"no-new-privileges=true", "seccomp=builtin", "apparmor=docker-default"}.issubset(security):
        raise AcceptanceError("required Docker security options are missing")
    for destination, minimum in {"/tmp": "size=64m", "/run": "size=16m", "/root/.cache": "size=512m", "/root/.config": "size=64m", "/root/.triton": "size=512m"}.items():
        if minimum not in str((inspected.get("tmpfs") or {}).get(destination) or ""):
            raise AcceptanceError(f"bounded tmpfs missing at {destination}")
    mounts = {item.get("destination"): item for item in inspected.get("mounts") or []}
    for destination, expected_rw in {"/run/coresome": False, "/root": False, "/workspace": True}.items():
        if destination not in mounts or bool(mounts[destination].get("rw")) != expected_rw:
            raise AcceptanceError(f"container mount policy mismatch at {destination}")
    if any(item.get("host_management_source") for item in inspected.get("mounts") or []):
        raise AcceptanceError("container has a host-management mount")
    labels = inspected.get("labels") or {}
    if labels.get("coresome.security.profile") != "v3" or labels.get("coresome.gpu.uuids") != expected_uuid:
        raise AcceptanceError("container security or GPU label mismatch")
    device_refs: list[str] = []
    for request in inspected.get("device_requests") or []:
        if request.get("Driver") in {"nvidia", "cdi"}:
            if int(request.get("Count") or 0) < 0:
                raise AcceptanceError("all-GPU Docker request is forbidden")
            for item in request.get("DeviceIDs") or []:
                text = str(item)
                device_refs.append(text.removeprefix("nvidia.com/gpu="))
    for device in inspected.get("devices") or []:
        path = str(device.get("PathOnHost") or "")
        if "nvidia.com/gpu=" in path:
            device_refs.append(path.split("nvidia.com/gpu=", 1)[1])
    if not device_refs or set(device_refs) != {expected_uuid}:
        raise AcceptanceError(f"exact CDI UUID mapping mismatch: {device_refs}")


def wait_file_bytes(
    bridge: Bridge, deployment_id: str, csrf: str, path: str, expected: bytes, timeout: int = 30
) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        status, _, content = bridge.files_request(
            deployment_id,
            csrf,
            "GET",
            "download?" + urllib.parse.urlencode({"path": path}),
        )
        if status == 200 and content == expected:
            return
        time.sleep(0.5)
    raise AcceptanceError(f"file content mismatch: {path}")


def exercise_file_manager(
    bridge: Bridge, deployment_id: str, marker: bytes
) -> dict[str, Any]:
    csrf = bridge.open_files_session(deployment_id)
    name = f"/phase14-{deployment_id[-8:]}.bin"
    bridge.upload_file(deployment_id, csrf, name, marker)
    status, _, downloaded = bridge.files_request(
        deployment_id, csrf, "GET", "download?" + urllib.parse.urlencode({"path": name})
    )
    if status != 200 or downloaded != marker:
        raise AcceptanceError("File Manager round trip failed")
    status, archive, _ = bridge.files_request(
        deployment_id,
        csrf,
        "POST",
        "archive",
        body={"paths": [name]},
    )
    if status != 200 or not str(archive.get("url") or "").startswith("/w/"):
        raise AcceptanceError("File Manager ZIP archive failed")
    status, _, zipped = bridge.call("GET", archive["url"])
    if status != 200:
        raise AcceptanceError("File Manager ZIP download failed")
    with zipfile.ZipFile(io.BytesIO(zipped)) as bundle:
        if bundle.testzip() is not None or bundle.namelist() != [name.lstrip("/")]:
            raise AcceptanceError("File Manager ZIP contents are invalid")
    return {"name": name, "sha256": hashlib.sha256(marker).hexdigest()}


def exercise_transfer(
    key: Path,
    known_hosts: Path,
    ready: dict[str, Any],
    directory: Path,
    marker: bytes,
) -> dict[str, Any]:
    ssh = ready["ssh"]
    common = [
        "-F",
        "/dev/null",
        "-4",
        "-i",
        str(key),
        "-o",
        "BatchMode=yes",
        "-o",
        "IdentitiesOnly=yes",
        "-o",
        "StrictHostKeyChecking=yes",
        "-o",
        f"UserKnownHostsFile={known_hosts}",
        "-o",
        "GlobalKnownHostsFile=/dev/null",
        "-o",
        "ConnectTimeout=10",
        "-o",
        "ServerAliveInterval=10",
        "-o",
        "ServerAliveCountMax=3",
    ]
    suffix = str(ssh["route"])[-8:]
    source = directory / f"phase14-scp-{suffix}.bin"
    source.write_bytes(marker)
    remote_scp = f"/workspace/phase14-scp-{suffix}.bin"
    target = f"{ssh['route']}@{PUBLIC_IP}:{remote_scp}"
    scp_started = time.monotonic()
    completed = run(
        ["scp", *common, "-P", str(ssh["port"]), str(source), target], timeout=60
    )
    if completed.returncode != 0:
        raise AcceptanceError("SCP upload failed")
    remote_hash = ssh_instance(
        key, known_hosts, ready, f"sha256sum {remote_scp}", timeout=30
    ).stdout.split()[0]
    if remote_hash != hashlib.sha256(marker).hexdigest():
        raise AcceptanceError("SCP upload checksum mismatch")
    scp_seconds = round(time.monotonic() - scp_started, 3)
    sftp_source = directory / f"phase14-sftp-source-{suffix}.bin"
    sftp_source.write_bytes(marker)
    remote_sftp = f"/workspace/phase14-sftp-roundtrip-{suffix}.bin"
    downloaded = directory / f"phase14-sftp-{suffix}.bin"
    batch = directory / f"phase14-sftp-{suffix}.batch"
    batch.write_text(
        f"put {sftp_source} {remote_sftp}\n"
        f"get {remote_sftp} {downloaded}\n"
        "ls -l /workspace\n"
        "bye\n",
        encoding="utf-8",
    )
    last_error = ""
    sftp_seconds = 0.0
    for attempt in range(1, 3):
        downloaded.unlink(missing_ok=True)
        started = time.monotonic()
        try:
            completed = run(
                [
                    "sftp",
                    "-F",
                    "/dev/null",
                    "-P",
                    str(ssh["port"]),
                    *common,
                    "-b",
                    str(batch),
                    f"{ssh['route']}@{PUBLIC_IP}",
                ],
                timeout=45,
            )
        except subprocess.TimeoutExpired:
            last_error = "timeout"
            if attempt < 2:
                continue
            break
        if (
            completed.returncode == 0
            and downloaded.is_file()
            and downloaded.read_bytes() == marker
        ):
            return {
                "scp_seconds": scp_seconds,
                "sftp_seconds": round(time.monotonic() - started, 3),
                "sftp_attempts": attempt,
            }
        last_error = completed.stderr[-200:]
        transient = any(
            text in last_error
            for text in (
                "Connection reset",
                "Connection closed",
                "closed by remote host",
            )
        )
        if not transient or attempt == 2:
            break
    raise AcceptanceError(f"SFTP round trip failed: {last_error or 'checksum mismatch'}")


def run_terminal_probe(bridge: Bridge, deployment_id: str, marker: str) -> None:
    result = bridge.post(
        "/terminal-probe", {"deployment_id": deployment_id, "marker": marker}, timeout=90
    )
    if not result.get("connected"):
        raise AcceptanceError("browser terminal did not connect")


def run_jupyter_probe(bridge: Bridge, deployment_id: str, marker: str) -> str:
    result = bridge.post(
        "/jupyter-probe",
        {"deployment_id": deployment_id, "expected_devices": 1, "marker": marker},
        timeout=120,
    )
    if not result.get("connected") or marker not in str(result.get("output") or ""):
        raise AcceptanceError("Jupyter CUDA kernel probe failed")
    return str(result["output"])


def start_light_gpu_workload(
    key: Path,
    known_hosts: Path,
    ready: dict[str, Any],
    expected_uuid: str,
    *,
    template: str,
    duration: int = 2100,
) -> dict[str, Any]:
    runtime = "cuda-cublas" if template == "ubuntu-cuda" else "pytorch"
    if runtime == "cuda-cublas":
        encoded = base64.b64encode(CUDA_WORKLOAD_SOURCE.encode("utf-8")).decode("ascii")
        prepare = (
            f"python3 -c \"import base64,pathlib; "
            f"pathlib.Path('/workspace/.phase14-cuda-workload.cu').write_bytes("
            f"base64.b64decode('{encoded}'))\"\n"
            "/usr/local/cuda/bin/nvcc -O2 -Wno-deprecated-gpu-targets "
            "-o /workspace/.phase14-cuda-workload "
            "/workspace/.phase14-cuda-workload.cu -lcublas\n"
            f"nohup /workspace/.phase14-cuda-workload {int(duration)} "
            "/workspace/phase14-workload.json </dev/null "
            ">/workspace/phase14-workload.log 2>&1 &\n"
        )
    else:
        encoded = base64.b64encode(PYTORCH_WORKLOAD.encode("utf-8")).decode("ascii")
        prepare = (
            f"python3 -c \"import base64,pathlib; "
            f"pathlib.Path('/tmp/phase14-pytorch-workload.py').write_bytes("
            f"base64.b64decode('{encoded}'))\"\n"
            f"nohup python3 /tmp/phase14-pytorch-workload.py {int(duration)} "
            "</dev/null >/workspace/phase14-workload.log 2>&1 &\n"
        )
    script = (
        "set -e\n"
        + prepare
        + "pid=$!\n"
        "for _ in $(seq 1 120); do\n"
        "  if [ -s /workspace/phase14-workload.json ] && kill -0 \"$pid\" 2>/dev/null; then\n"
        "    printf '%s' \"$pid\"; exit 0\n"
        "  fi\n"
        "  if ! kill -0 \"$pid\" 2>/dev/null; then\n"
        "    tail -n 20 /workspace/phase14-workload.log >&2\n"
        "    exit 1\n"
        "  fi\n"
        "  sleep 0.5\n"
        "done\n"
        "tail -n 20 /workspace/phase14-workload.log >&2\n"
        "exit 1\n"
    )
    command = "bash -lc " + shlex.quote(script)
    started = time.monotonic()
    pid = ssh_instance(
        key,
        known_hosts,
        ready,
        command,
        timeout=180,
        attempts=1,
    ).stdout.strip()
    if not pid.isdigit():
        raise AcceptanceError("synthetic GPU workload did not start")
    return {
        "pid": int(pid),
        "runtime": runtime,
        "startup_seconds": round(time.monotonic() - started, 3),
        "gpu_uuid": expected_uuid,
    }


def curl_json(
    method: str,
    path: str,
    *,
    body: dict[str, Any] | None = None,
    jar: Path | None = None,
    timeout: int = 30,
) -> tuple[int, dict[str, Any], bytes]:
    command = [
        "curl",
        "-sS",
        "--max-time",
        str(timeout),
        "--resolve",
        f"coresome.eu:443:{PUBLIC_IP}",
        "-X",
        method,
        "-H",
        "Accept: application/json",
        "-H",
        f"Origin: {PUBLIC_ORIGIN}",
        "-w",
        "\n__STATUS__%{http_code}",
    ]
    if jar is not None:
        command.extend(["-c", str(jar), "-b", str(jar)])
    if body is not None:
        command.extend(["-H", "Content-Type: application/json", "--data-binary", json.dumps(body)])
    command.append(PUBLIC_ORIGIN + path)
    completed = subprocess.run(
        command,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=timeout + 5,
        check=False,
    )
    if completed.returncode != 0:
        raise AcceptanceError("public curl request failed")
    raw, marker, status_text = completed.stdout.rpartition(b"\n__STATUS__")
    status = int(status_text)
    try:
        payload = json.loads(raw.decode("utf-8"))
        if not isinstance(payload, dict):
            payload = {}
    except Exception:
        payload = {}
    return status, payload, raw


def cross_account_probe(
    bridge: Bridge,
    owner_deployment_id: str,
    owner_invoice_id: str,
    directory: Path,
) -> dict[str, Any]:
    email = f"paul.somesan02+phase14cross{secrets.token_hex(4)}@gmail.com"
    password = "Phase14-CrossAccount-42!"
    status, invite, _ = bridge.call(
        "POST",
        "/api/v1/admin/invites",
        {"email": email, "ttl_hours": 2},
        headers={"Origin": "http://100.119.169.43:8443"},
        surface="admin",
    )
    if status != 201 or not invite.get("invite_code"):
        raise AcceptanceError("temporary internal invitation failed")
    status, registered, _ = curl_json(
        "POST",
        "/api/v1/auth/register",
        body={
            "email": email,
            "display_name": "Phase 14 Controlled Cross Account",
            "password": password,
            "confirm_password": password,
            "invite_code": invite["invite_code"],
        },
    )
    if status not in {200, 201, 202} or not registered.get("accepted"):
        raise AcceptanceError("temporary account registration failed")
    deadline = time.monotonic() + 30
    user_id = ""
    while time.monotonic() < deadline:
        status, overview, _ = bridge.call(
            "GET", "/api/v1/admin/overview", surface="admin"
        )
        if status != 200:
            raise AcceptanceError("administrator overview failed")
        user = next(
            (
                item
                for item in overview.get("customers") or []
                if str(item.get("email") or "").lower() == email.lower()
            ),
            None,
        )
        if user:
            user_id = str(user["id"])
            break
        time.sleep(1)
    if not user_id:
        raise AcceptanceError("temporary account did not appear in administration")
    try:
        status, approved, _ = bridge.call(
            "POST",
            f"/api/v1/admin/accounts/{urllib.parse.quote(user_id)}/status",
            {"status": "APPROVED", "reason": "Phase 14 controlled isolation test"},
            headers={"Origin": "http://100.119.169.43:8443"},
            surface="admin",
        )
        if status != 200 or approved.get("status") != "APPROVED":
            raise AcceptanceError("temporary account approval failed")
        jar = directory / "cross-account.cookies"
        status, login, _ = curl_json(
            "POST",
            "/api/v1/auth/login",
            body={"email": email, "password": password},
            jar=jar,
        )
        if status != 200:
            raise AcceptanceError("temporary account login failed")
        instance_status, _, _ = curl_json(
            "GET",
            f"/api/v1/instances/{urllib.parse.quote(owner_deployment_id)}",
            jar=jar,
        )
        invoice_status, _, _ = curl_json(
            "GET",
            f"/api/v1/billing/invoices/{urllib.parse.quote(owner_invoice_id)}/pdf",
            jar=jar,
        )
        files_status, _, _ = curl_json(
            "GET",
            f"/w/{urllib.parse.quote(owner_deployment_id)}/files/api/session",
            jar=jar,
        )
        billing_status, billing, _ = curl_json("GET", "/api/v1/billing/summary", jar=jar)
        if instance_status != 404 or invoice_status != 404 or files_status not in {401, 403, 404}:
            raise AcceptanceError("cross-account resource isolation failed")
        if billing_status != 200 or billing.get("usage"):
            raise AcceptanceError("temporary account unexpectedly has owner billing data")
        return {
            "instance_status": instance_status,
            "invoice_status": invoice_status,
            "files_status": files_status,
            "billing_usage_rows": len(billing.get("usage") or []),
            "passed": True,
        }
    finally:
        bridge.call(
            "POST",
            f"/api/v1/admin/accounts/{urllib.parse.quote(user_id)}/status",
            {"status": "SUSPENDED", "reason": "Phase 14 controlled isolation test complete"},
            headers={"Origin": "http://100.119.169.43:8443"},
            surface="admin",
        )


def monitor_snapshot(
    bridge: Bridge,
    instance_ids: list[str],
    *,
    opening_available: float,
    opening_run_balance: float,
    remaining_authorized_usd: float,
    reserve_balance_usd: float,
    expected_rate: float,
    host_counts: dict[str, int],
) -> dict[str, Any]:
    status, payload, _ = bridge.call("GET", "/api/v1/instances")
    if status != 200:
        raise AcceptanceError("instance list unavailable during monitoring")
    active = {
        item["id"]: item
        for item in payload.get("instances") or []
        if item.get("id") in set(instance_ids)
    }
    ready_count = sum(item.get("status") == "READY" for item in active.values())
    mapping = mapping_for(instance_ids)
    control = mapping["state"]
    if ready_count != len(instance_ids):
        raise AcceptanceError(f"only {ready_count}/{len(instance_ids)} instances are READY")
    claims = control["claims"]
    if len(claims) != len(instance_ids) or len({item["gpu_uuid"] for item in claims}) != len(instance_ids):
        raise AcceptanceError("GPU claims are missing or duplicated during occupancy")
    if control["active_instances"] != len(instance_ids):
        raise AcceptanceError("control plane active instance count drifted")
    hosts = {item["host_id"]: item for item in control["hosts"]}
    if len(hosts) != 4 or any(item["status"] != "ONLINE" for item in hosts.values()):
        raise AcceptanceError("a physical host is offline during monitoring")
    max_heartbeat_age = max(time.time() - float(item["last_seen"]) for item in hosts.values())
    if max_heartbeat_age > 30:
        raise AcceptanceError(f"agent heartbeat is stale: {max_heartbeat_age}")
    billing = billing_summary(bridge)
    rate = float(billing.get("current_spending_rate_usd") or 0)
    if abs(rate - expected_rate) > 0.00001:
        raise AcceptanceError(f"unexpected concurrent billing rate {rate}")
    if int(billing.get("billable_reservation_count") or 0) != len(instance_ids):
        raise AcceptanceError("billable reservation count differs from allocations")
    available_after = float(billing.get("available_after_open_usage_usd") or 0)
    paid_balance = float(billing.get("paid_balance_usd") or 0)
    run_spend = max(0.0, opening_run_balance - paid_balance)
    if paid_balance < reserve_balance_usd:
        raise AcceptanceError(
            f"mandatory ${reserve_balance_usd:.2f} paid-balance reserve would be crossed"
        )
    if run_spend > remaining_authorized_usd + 0.000001:
        raise AcceptanceError(
            f"authorized acceptance budget would be exceeded: spent ${run_spend:.8f} of "
            f"${remaining_authorized_usd:.8f} remaining"
        )
    health = all_fleet_health()
    host_summary: dict[str, Any] = {}
    total_instances = 0
    total_miners = 0
    max_temperature = 0.0
    max_power = 0.0
    observed_power_limits: set[float] = set()
    min_disk_free = 10**18
    for host, data in health.items():
        running = [item for item in data["customer_containers"] if str(item["status"]).startswith("Up")]
        total_instances += len(data["customer_containers"])
        total_miners += len(data["miners"])
        if len(data["customer_containers"]) != host_counts[host] or len(running) != host_counts[host]:
            raise AcceptanceError(f"customer container count drifted on {host}")
        if data["miners"]:
            raise AcceptanceError(f"mining remained active during full occupancy on {host}")
        if data["xid_count"]:
            raise AcceptanceError(f"NVIDIA Xid recorded on {host}")
        host_max_temperature = max(float(gpu["temperature"]) for gpu in data["gpus"])
        host_max_power = max(float(gpu["power_draw"]) for gpu in data["gpus"])
        max_temperature = max(max_temperature, host_max_temperature)
        max_power = max(max_power, host_max_power)
        observed_power_limits.update(float(gpu["power_limit"]) for gpu in data["gpus"])
        min_disk_free = min(min_disk_free, int(data["disk_free_bytes"]))
        host_summary[host] = {
            "customer_containers": len(data["customer_containers"]),
            "miner_containers": len(data["miners"]),
            "max_temperature_c": host_max_temperature,
            "power_draw_w": [round(float(gpu["power_draw"]), 2) for gpu in data["gpus"]],
            "power_limit_w": [float(gpu["power_limit"]) for gpu in data["gpus"]],
            "utilization_percent": [float(gpu["utilization"]) for gpu in data["gpus"]],
            "vram_used_mib": [float(gpu["memory_used"]) for gpu in data["gpus"]],
            "gpu_metrics": {
                gpu["uuid"]: {
                    "utilization_percent": float(gpu["utilization"]),
                    "vram_used_mib": float(gpu["memory_used"]),
                    "power_draw_w": round(float(gpu["power_draw"]), 2),
                    "power_limit_w": float(gpu["power_limit"]),
                    "temperature_c": float(gpu["temperature"]),
                }
                for gpu in data["gpus"]
            },
            "xid_events": int(data["xid_count"]),
            "load1": data["load1"],
            "memory_available_bytes": data["memory_available_bytes"],
            "disk_free_bytes": data["disk_free_bytes"],
        }
    if total_instances != len(instance_ids) or total_miners != 0:
        raise AcceptanceError("full-occupancy container accounting failed")
    if max_temperature >= 86:
        raise AcceptanceError(f"GPU temperature exceeded safe acceptance threshold: {max_temperature}")
    if observed_power_limits != {320.0}:
        raise AcceptanceError(
            f"configured GPU power limits changed: {sorted(observed_power_limits)}"
        )
    if max_power > 330:
        raise AcceptanceError(f"GPU power exceeded configured limit: {max_power}")
    if min_disk_free < 100 * 1024**3:
        raise AcceptanceError("disk free space fell below 100 GiB")
    return {
        "captured_at": time.time(),
        "ready_instances": ready_count,
        "gpu_claims": len(claims),
        "unique_gpu_claims": len({item["gpu_uuid"] for item in claims}),
        "hosts_online": len(hosts),
        "max_agent_heartbeat_age_s": round(max_heartbeat_age, 3),
        "billing": {
            "open_usage_usd": billing.get("open_usage_usd"),
            "available_after_open_usage_usd": available_after,
            "paid_balance_usd": paid_balance,
            "run_spend_usd": round(run_spend, 8),
            "remaining_authorized_usd": round(remaining_authorized_usd, 8),
            "reserve_balance_usd": reserve_balance_usd,
            "current_spending_rate_usd": rate,
            "spent_since_run_open_usd": round(opening_available - available_after, 8),
        },
        "hosts": host_summary,
        "max_temperature_c": max_temperature,
        "max_power_draw_w": max_power,
        "configured_power_limits_w": sorted(observed_power_limits),
        "min_disk_free_bytes": min_disk_free,
        "customer_containers": total_instances,
        "miner_containers": total_miners,
    }


def financial_database_state(
    instance_ids: list[str], owner_user_id: str = ""
) -> dict[str, Any]:
    payload = base64.b64encode(
        json.dumps({"instance_ids": instance_ids, "owner_user_id": owner_user_id}).encode()
    ).decode()
    return vps_python(
        r'''
import base64, json, sys
from pathlib import Path
import psycopg
from psycopg.rows import dict_row
request=json.loads(base64.b64decode(sys.argv[1]))
ids=request['instance_ids']; owner_user_id=request['owner_user_id']
dsn=Path('/etc/coresome-commercial/postgres.dsn').read_text().strip()
with psycopg.connect(dsn, autocommit=True, row_factory=dict_row) as c:
    snapshots=[dict(row) for row in c.execute(
        "select usage_interval_id, deployment_id, started_at, stopped_at, billable_seconds, gpu_seconds, cost_usd::text as cost_usd, (cost_usd * 100000000)::numeric(30,0)::bigint as cost_units, billed, charge_kind from usage_snapshots where deployment_id = ANY(%s) order by started_at, usage_interval_id",
        (ids,),
    ).fetchall()]
    meters=[dict(row) for row in c.execute(
        "select usage_interval_id, deployment_id, charged_units, last_cost_units from real_usage_meter where deployment_id = ANY(%s) order by usage_interval_id",
        (ids,),
    ).fetchall()]
    counts={}
    for table in ('payment_orders','payment_webhook_events','invoice_records','invoice_collections','promotional_credit_ledger'):
        counts[table]=int(c.execute(f'select count(*) as total from {table}').fetchone()['total'])
    ledger=c.execute("select coalesce(sum(amount_units),0)::bigint as net from real_credit_ledger").fetchone()['net']
    snapshot_ids=[row['usage_interval_id'] for row in snapshots]
    snapshot_ledger=[dict(row) for row in c.execute(
        "select id, entry_type, amount_units, balance_after_units, idempotency_key, reference_id from real_credit_ledger where reference_type = 'usage_snapshot' and reference_id = ANY(%s) order by created_at, id",
        (snapshot_ids,),
    ).fetchall()] if snapshot_ids else []
    owner_summary = {'owner_ledger_net_units': 0}
    if owner_user_id:
        row=c.execute(
            "select coalesce(sum(amount_units),0)::bigint as net from real_credit_ledger where user_id = %s",
            (owner_user_id,),
        ).fetchone()
        owner_summary = {
            'owner_ledger_net_units': int(row['net']),
        }
    other_usage=int(c.execute(
        "select count(*) as total from usage_snapshots where deployment_id <> ALL(%s)",
        (ids,),
    ).fetchone()['total']) if ids else int(c.execute('select count(*) as total from usage_snapshots').fetchone()['total'])
print(json.dumps({
    'snapshots':snapshots,
    'meters':meters,
    'counts':counts,
    'real_ledger_net_units':int(ledger),
    'other_usage_rows':other_usage,
    'snapshot_ledger':snapshot_ledger,
    'snapshot_ledger_entry_count':len(snapshot_ledger),
    'snapshot_ledger_unique_idempotency_keys':len({row['idempotency_key'] for row in snapshot_ledger}),
    'snapshot_ledger_net_units':sum(int(row['amount_units']) for row in snapshot_ledger),
    'snapshot_ledger_min_balance_after_units':min((int(row['balance_after_units']) for row in snapshot_ledger), default=None),
    **owner_summary,
}))
''',
        [payload],
        timeout=60,
    )


def write_evidence(path: Path, evidence: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    path.write_text(json.dumps(evidence, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    os.chmod(path, 0o600)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=("partial", "full"), default="full")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--bridge", default="http://127.0.0.1:9333")
    parser.add_argument("--token-file", type=Path, default=Path("/tmp/phase14-bridge-token"))
    parser.add_argument("--prior-acceptance-spend-usd", default="0.91685482")
    parser.add_argument("--authorized-ceiling-usd", default="4.40")
    parser.add_argument("--reserve-balance-usd", default="1.00")
    args = parser.parse_args()
    bridge = Bridge(args.bridge, args.token_file)
    evidence: dict[str, Any] = {
        "phase": "14-live-acceptance",
        "mode": args.mode,
        "started_at": int(time.time()),
        "credentials_recorded": False,
        "deployments": [],
        "stages": {},
        "passed": False,
    }
    created: list[str] = []
    temporary = Path(tempfile.mkdtemp(prefix="phase14-live-acceptance-"))
    os.chmod(temporary, 0o700)
    key_id = ""

    def record() -> None:
        evidence["updated_at"] = int(time.time())
        write_evidence(args.output, evidence)

    try:
        status, session, _ = bridge.call("GET", "/api/v1/auth/session")
        if status != 200 or not session.get("authenticated"):
            raise AcceptanceError("owner public session is not authenticated")
        evidence["stages"]["owner_session"] = {
            "authenticated": True,
            "role": session["user"]["role"],
        }
        owner_user_id = str(session["user"].get("id") or "")
        if not owner_user_id:
            raise AcceptanceError("owner session has no user identifier")
        opening = billing_summary(bridge)
        opening_paid_balance = Decimal(str(opening["paid_balance_usd"]))
        prior_acceptance_spend = Decimal(args.prior_acceptance_spend_usd)
        authorized_ceiling = Decimal(args.authorized_ceiling_usd)
        reserve_balance = Decimal(args.reserve_balance_usd)
        remaining_authorized = authorized_ceiling - prior_acceptance_spend
        available_above_reserve = opening_paid_balance - reserve_balance
        minimum_projected_run = Decimal("3.25")
        if remaining_authorized < minimum_projected_run:
            required = minimum_projected_run - remaining_authorized
            raise AcceptanceError(
                "authorization is insufficient for the measured ramp, 30-minute window "
                f"and lifecycle margin; increase the cumulative ceiling by ${required:.2f}"
            )
        if available_above_reserve < minimum_projected_run:
            required = minimum_projected_run - available_above_reserve
            raise AcceptanceError(
                f"paid balance cannot fund the projected run while preserving "
                f"${reserve_balance:.2f}; add at least ${required:.2f} of paid credit"
            )
        usable_test_budget = min(remaining_authorized, available_above_reserve)
        if float(opening["promotional_balance_usd"]) != 0:
            raise AcceptanceError("unexpected promotional balance on owner account")
        opening_finance = financial_database_state([], owner_user_id)
        evidence["opening_billing"] = {
            "paid_balance_usd": opening["paid_balance_usd"],
            "promotional_balance_usd": opening["promotional_balance_usd"],
            "available_after_open_usage_usd": opening["available_after_open_usage_usd"],
            "open_usage_usd": opening["open_usage_usd"],
            "prior_acceptance_spend_usd": float(prior_acceptance_spend),
            "authorized_acceptance_ceiling_usd": float(authorized_ceiling),
            "remaining_authorized_usd": float(remaining_authorized),
            "available_above_reserve_usd": float(available_above_reserve),
            "usable_test_budget_usd": float(usable_test_budget),
            "reserve_balance_usd": float(reserve_balance),
        }
        baseline = baseline_miners()
        evidence["baseline_miners"] = baseline
        record()
        print(
            "PREFLIGHT owner_balance=", opening["paid_balance_usd"],
            "remaining_authorized=", f"${remaining_authorized:.8f}",
            "miners=", {host: len(items) for host, items in baseline.items()},
            flush=True,
        )
        key_path, key_record = register_ssh_key(bridge, temporary)
        key_id = str(key_record["id"])
        offers = current_offers(bridge)

        if args.mode == "full":
            pre_state = control_state()
            if pre_state["active_instances"] != 0 or pre_state["claims"]:
                raise AcceptanceError("full-fleet test requires zero active allocations")
            if any(len(baseline[host]) != count for host, count in {"rig1": 4, "rig2": 5, "rig3": 6, "rig4": 5}.items()):
                raise AcceptanceError("full-fleet test requires 20 mining GPUs")
            resource_plan: dict[str, Any] = {}
            for host_id, item in {
                row["host_id"]: row for row in pre_state["hosts"]
            }.items():
                specs = [spec for spec in PLAN if spec["host"] == host_id]
                required_vcpus = sum(int(spec["vcpus"]) for spec in specs)
                required_memory_mb = sum(int(spec["memory_mb"]) for spec in specs)
                required_storage_bytes = sum(
                    20 * 1024**3 for _spec in specs
                )
                allocation_memory_headroom_mb = 2048
                if (
                    item.get("status") != "ONLINE"
                    or not item.get("scheduling_enabled")
                    or item.get("operator_state") != "NORMAL"
                ):
                    raise AcceptanceError(f"{host_id} is not in normal scheduling state")
                if required_vcpus > int(item["usable_vcpus"]):
                    raise AcceptanceError(f"{host_id} has insufficient planned vCPU capacity")
                if (
                    required_memory_mb + allocation_memory_headroom_mb
                    > int(item["usable_memory_mb"])
                ):
                    raise AcceptanceError(f"{host_id} has insufficient planned memory capacity")
                if required_storage_bytes > int(item["storage_uncommitted_bytes"]):
                    raise AcceptanceError(f"{host_id} has insufficient planned storage capacity")
                resource_plan[host_id] = {
                    "instances": len(specs),
                    "required_vcpus": required_vcpus,
                    "usable_vcpus": int(item["usable_vcpus"]),
                    "required_memory_mb": required_memory_mb,
                    "allocation_memory_headroom_mb": allocation_memory_headroom_mb,
                    "usable_memory_mb": int(item["usable_memory_mb"]),
                    "required_storage_bytes": required_storage_bytes,
                    "uncommitted_storage_bytes": int(item["storage_uncommitted_bytes"]),
                }
            evidence["fleet_resource_plan"] = resource_plan

            status, catalog, _ = bridge.call("GET", "/api/v1/public/templates")
            if status != 200:
                raise AcceptanceError("public template catalog unavailable")
            catalog_by_id = {item["id"]: item for item in catalog.get("templates") or []}
            for template_id in {spec["template"] for spec in PLAN}:
                template = catalog_by_id.get(template_id)
                if (
                    not template
                    or not template.get("commercial_supply_chain_qualified")
                    or template.get("qualification") != "production-qualified"
                    or template.get("catalog_tier") != "production"
                ):
                    raise AcceptanceError(
                        f"template {template_id} is not production supply-chain qualified"
                    )
            evidence["template_qualification"] = {
                "required_templates": sorted({spec["template"] for spec in PLAN}),
                "commercial_supply_chain_qualified": True,
            }

            deployed_by_key: dict[str, dict[str, Any]] = {}
            # Provision sequentially so each user-facing quote sees the
            # reservations created by the prior request. The final 20
            # instances still run concurrently; this avoids deliberately
            # racing stale offer snapshots during setup.
            for spec in PLAN:
                current_offer = offer_for(spec, current_offers(bridge))
                result = deploy_spec(bridge, spec, current_offer, key_id)
                deployed_by_key[spec["key"]] = {**spec, **result}
                created.append(result["deployment_id"])
                print(f"DEPLOYED {spec['key']} {result['deployment_id']} rate={result['expected_hourly_usd']}", flush=True)

            instance_ids = [deployed_by_key[spec["key"]]["deployment_id"] for spec in PLAN]
            spec_by_id = {item["deployment_id"]: item for item in deployed_by_key.values()}
            evidence["deployments"] = [deployed_by_key[spec["key"]] for spec in PLAN]
            evidence["planned_hourly_usd"] = round(sum(float(item["expected_hourly_usd"]) for item in evidence["deployments"]), 8)
            if abs(evidence["planned_hourly_usd"] - 5.50) > 0.00001:
                raise AcceptanceError(f"planned hourly total is {evidence['planned_hourly_usd']}")
            record()
            # Agents intentionally provision commands serially per host. Six
            # queued GPUs can take close to the scheduler's 15-minute
            # provisioning deadline, so allow the full authoritative window.
            ready = wait_all_ready(bridge, instance_ids, timeout=1080)
            occupancy_started = time.monotonic()
            evidence["all_ready_at"] = int(time.time())
            print("FULL_READY 20/20", flush=True)

            mapping_result = mapping_for(instance_ids)
            mappings = mapping_result["mappings"]
            unique_uuids = {mapping["gpu_uuids"][0] for mapping in mappings.values()}
            if len(unique_uuids) != 20:
                raise AcceptanceError("20 instances did not receive 20 unique GPUs")
            host_expected = {"rig1": 4, "rig2": 5, "rig3": 6, "rig4": 5}
            mapped_hosts = {
                host: sum(1 for item in mappings.values() if item["host_id"] == host)
                for host in HOSTS
            }
            if mapped_hosts != host_expected:
                raise AcceptanceError(f"per-host allocation counts differ: {mapped_hosts}")
            billing_full = billing_summary(bridge)
            if abs(float(billing_full["current_spending_rate_usd"]) - 5.50) > 0.00001:
                raise AcceptanceError(
                    f"full-fleet billing rate is {billing_full['current_spending_rate_usd']}"
                )
            opening_available = float(
                billing_full["available_after_open_usage_usd"]
            )
            monitor_samples: list[dict[str, Any]] = []

            def capture_monitor_sample(stage: str) -> dict[str, Any]:
                elapsed = time.monotonic() - occupancy_started
                sample = monitor_snapshot(
                    bridge,
                    instance_ids,
                    opening_available=opening_available,
                    opening_run_balance=float(opening_paid_balance),
                    remaining_authorized_usd=float(usable_test_budget),
                    reserve_balance_usd=float(reserve_balance),
                    expected_rate=5.50,
                    host_counts=host_expected,
                )
                sample["elapsed_s"] = round(elapsed, 1)
                sample["stage"] = stage
                monitor_samples.append(sample)
                evidence["occupancy_monitor"] = {
                    "requested_seconds": 1800,
                    "samples": monitor_samples,
                }
                record()
                print(
                    f"MONITOR stage={stage} elapsed={int(elapsed)}s "
                    f"ready={sample['ready_instances']} claims={sample['gpu_claims']} "
                    f"spent={sample['billing']['spent_since_run_open_usd']} "
                    f"max_temp={sample['max_temperature_c']} "
                    f"max_power={sample['max_power_draw_w']}",
                    flush=True,
                )
                return sample

            known_hosts = temporary / "known_hosts"
            first_ssh = next(
                item
                for item in ready.values()
                if item.get("ssh", {}).get("available")
            )
            ssh_fingerprint = scan_public_ssh_host(first_ssh, known_hosts)
            evidence["public_ssh_host_key"] = ssh_fingerprint
            time.sleep(10)

            # Start a modest synthetic CUDA workload on every instance for the
            # full observation window.
            workload_results: dict[str, dict[str, Any]] = {}
            with ThreadPoolExecutor(max_workers=2) as pool:
                futures = {
                    pool.submit(
                        start_light_gpu_workload,
                        key_path,
                        known_hosts,
                        ready[instance_id],
                        mappings[instance_id]["gpu_uuids"][0],
                        template=spec_by_id[instance_id]["template"],
                    ): instance_id
                    for instance_id in instance_ids
                }
                for future in as_completed(futures):
                    instance_id = futures[future]
                    workload_results[instance_id] = future.result()
            evidence["synthetic_workloads"] = [
                {
                    "key": spec_by_id[instance_id]["key"],
                    **workload_results[instance_id],
                }
                for instance_id in instance_ids
            ]
            time.sleep(10)
            capture_monitor_sample("workload_started")
            # Verify the exact container security and resource configuration.
            inspected_by_instance: dict[str, dict[str, Any]] = {}
            for host in HOSTS:
                host_items = [
                    {
                        "instance_id": instance_id,
                        "container_name": mapping["container_name"],
                    }
                    for instance_id, mapping in mappings.items()
                    if mapping["host_id"] == host
                ]
                inspected = inspect_host_instances(host, host_items)
                for item in inspected:
                    instance_id = item["instance_id"]
                    spec = spec_by_id[instance_id]
                    expected_uuid = mappings[instance_id]["gpu_uuids"][0]
                    if item.get("container_id") != mappings[instance_id]["container_name"]:
                        # Docker inspect Id and name are different; compare the
                        # authoritative name label below.
                        pass
                    validate_container_policy(
                        item,
                        expected_uuid,
                        int(spec["vcpus"]),
                        int(spec["memory_mb"]),
                    )
                    inspected_by_instance[instance_id] = item
            evidence["container_security"] = {
                "instances_checked": len(inspected_by_instance),
                "exact_cdi_mapping": True,
                "security_profile": "v3",
                "capabilities": sorted(CAPABILITIES),
                "privileged": False,
                "readonly_root": True,
                "seccomp": "builtin",
                "apparmor": "docker-default",
                "no_new_privileges": True,
                "pids_limit": 512,
                "oom_score_adj": 500,
            }

            ssh_results: dict[str, dict[str, Any]] = {}

            def accept_ssh_result(
                instance_id: str, result: dict[str, Any]
            ) -> None:
                spec = spec_by_id[instance_id]
                if result["device_uuids"] != mappings[instance_id]["gpu_uuids"]:
                    raise AcceptanceError("exact GPU UUID visibility mismatch")
                cpu_parts = result.get("cpu_max", "").split()
                if len(cpu_parts) != 2 or cpu_parts[0] == "max":
                    raise AcceptanceError("container CPU quota is missing")
                actual_vcpus = float(cpu_parts[0]) / float(cpu_parts[1])
                if abs(actual_vcpus - int(spec["vcpus"])) > 0.001:
                    raise AcceptanceError("live container CPU quota mismatch")
                if int(result.get("memory_max") or 0) != int(spec["memory_mb"]) * 1024 * 1024:
                    raise AcceptanceError("live container memory limit mismatch")
                if spec["template"] == "ubuntu-cuda":
                    if not result.get("cuda_workload_ok"):
                        raise AcceptanceError("CUDA toolkit workload failed")
                elif abs(float(result.get("matrix_value") or 0) - 512.0) > 0.01:
                    raise AcceptanceError("PyTorch CUDA workload failed")
                ssh_results[instance_id] = result

            # Exercise the previously failing eight-session case with all
            # connections released together by a barrier. First wait for the
            # independent monitor's own SSH probe on this host to finish so the
            # test is exactly eight connections rather than nine.
            burst_ids = instance_ids[:8]
            idle_wait = wait_external_monitor_idle()
            barrier = threading.Barrier(len(burst_ids))

            def burst_call(instance_id: str) -> tuple[str, dict[str, Any], float]:
                barrier.wait(timeout=30)
                started = time.monotonic()
                result = verify_ssh_workload(
                    key_path,
                    known_hosts,
                    ready[instance_id],
                    mappings[instance_id]["gpu_uuids"][0],
                    require_torch=spec_by_id[instance_id]["template"]
                    != "ubuntu-cuda",
                    attempts=1,
                )
                return instance_id, result, time.monotonic() - started

            burst_started = time.monotonic()
            with ThreadPoolExecutor(max_workers=8) as pool:
                futures = [pool.submit(burst_call, instance_id) for instance_id in burst_ids]
                for future in as_completed(futures):
                    instance_id, result, _duration = future.result()
                    accept_ssh_result(instance_id, result)
            evidence["ssh_concurrency_burst"] = {
                "requested_simultaneous_sessions": 8,
                "successful_sessions": 8,
                "attempts_per_session": 1,
                "barrier_synchronized": True,
                "external_monitor_idle_wait_s": idle_wait,
                "wall_seconds": round(time.monotonic() - burst_started, 3),
                "instance_keys": [spec_by_id[instance_id]["key"] for instance_id in burst_ids],
                "passed": True,
            }
            print("SSH_CONCURRENCY_BURST_VERIFIED 8/8", flush=True)
            record()

            # Verify the remaining twelve instances with retry tolerance for a
            # transient network interruption. The dedicated eight-session burst
            # above remains the authoritative concurrency check.
            remaining_ssh_ids = instance_ids[8:]
            with ThreadPoolExecutor(max_workers=2) as pool:
                futures = {
                    pool.submit(
                        verify_ssh_workload,
                        key_path,
                        known_hosts,
                        ready[instance_id],
                        mappings[instance_id]["gpu_uuids"][0],
                        require_torch=spec_by_id[instance_id]["template"]
                        != "ubuntu-cuda",
                    ): instance_id
                    for instance_id in remaining_ssh_ids
                }
                for future in as_completed(futures):
                    instance_id = futures[future]
                    accept_ssh_result(instance_id, future.result())
            evidence["ssh_cuda_pytorch"] = {
                "instances_checked": len(ssh_results),
                "unique_gpu_uuids": len({item["device_uuids"][0] for item in ssh_results.values()}),
                "cuda_instances_checked": len(ssh_results),
                "pytorch_instances_checked": sum(
                    spec_by_id[instance_id]["template"] != "ubuntu-cuda"
                    for instance_id in ssh_results
                ),
                "cuda_toolkit_instances_checked": sum(
                    spec_by_id[instance_id]["template"] == "ubuntu-cuda"
                    for instance_id in ssh_results
                ),
                "torch_versions": sorted(
                    {
                        str(item["torch_version"])
                        for item in ssh_results.values()
                        if item.get("torch_version") is not None
                    }
                ),
                "cuda_versions": sorted(
                    {
                        str(item["torch_cuda"])
                        for item in ssh_results.values()
                        if item.get("torch_cuda") is not None
                    }
                ),
                "cuda_toolkit_versions": sorted(
                    {
                        str(item["cuda_toolkit"])
                        for item in ssh_results.values()
                        if item.get("cuda_toolkit")
                    }
                ),
                "passed": True,
            }
            print("SECURITY_AND_SSH_VERIFIED 20/20", flush=True)
            record()
            capture_monitor_sample("security_and_ssh_verified")

            representative_specs = [
                next(spec for spec in PLAN if spec["host"] == host)
                for host in ("rig1", "rig2", "rig3", "rig4")
            ]
            representative_ids = [
                deployed_by_key[spec["key"]]["deployment_id"]
                for spec in representative_specs
            ]
            file_markers = {instance_id: secrets.token_bytes(65536) for instance_id in representative_ids}
            file_names: dict[str, str] = {}
            representative_results: list[dict[str, Any]] = []
            for spec, instance_id in zip(representative_specs, representative_ids):
                marker = file_markers[instance_id]
                file_result = exercise_file_manager(bridge, instance_id, marker)
                file_names[instance_id] = file_result["name"]
                transfer = exercise_transfer(
                    key_path,
                    known_hosts,
                    ready[instance_id],
                    temporary,
                    marker,
                )
                terminal_marker = f"PHASE14_TERM_{spec['key'].replace('-', '_').upper()}"
                run_terminal_probe(bridge, instance_id, terminal_marker)
                csrf = bridge.open_files_session(instance_id)
                wait_file_bytes(
                    bridge,
                    instance_id,
                    csrf,
                    "/phase14-terminal-marker.txt",
                    terminal_marker.encode("ascii"),
                )
                jupyter_marker = f"PHASE14_JUPYTER_{spec['key'].replace('-', '_').upper()}"
                jupyter_output = run_jupyter_probe(bridge, instance_id, jupyter_marker)
                wait_file_bytes(
                    bridge,
                    instance_id,
                    csrf,
                    "/jupyter-marker.txt",
                    jupyter_marker.encode("ascii"),
                )
                representative_results.append(
                    {
                        "key": spec["key"],
                        "instance_id": instance_id,
                        "file_manager": file_result["sha256"],
                        "zip": True,
                        "scp_sftp": True,
                        "transfer": transfer,
                        "terminal": True,
                        "jupyter": jupyter_output,
                    }
                )
            evidence["workspace_acceptance"] = representative_results

            status, invoices, _ = bridge.call("GET", "/api/v1/billing/invoices")
            invoice_items = invoices.get("invoices") or []
            owner_invoice_id = str(invoice_items[0]["id"]) if invoice_items else ""
            evidence["cross_account_isolation"] = cross_account_probe(
                bridge,
                representative_ids[0],
                owner_invoice_id,
                temporary,
            )
            print("WORKSPACE_AND_CROSS_ACCOUNT_VERIFIED", flush=True)
            record()
            capture_monitor_sample("workspace_and_isolation_verified")

            while True:
                elapsed = time.monotonic() - occupancy_started
                sample = monitor_snapshot(
                    bridge,
                    instance_ids,
                    opening_available=opening_available,
                    opening_run_balance=float(opening_paid_balance),
                    remaining_authorized_usd=float(usable_test_budget),
                    reserve_balance_usd=float(reserve_balance),
                    expected_rate=5.50,
                    host_counts=host_expected,
                )
                sample["elapsed_s"] = round(elapsed, 1)
                sample["stage"] = "continuous"
                monitor_samples.append(sample)
                evidence["occupancy_monitor"] = {
                    "requested_seconds": 1800,
                    "samples": monitor_samples,
                }
                record()
                print(
                    f"MONITOR elapsed={int(elapsed)}s ready={sample['ready_instances']} "
                    f"claims={sample['gpu_claims']} spent={sample['billing']['spent_since_run_open_usd']} "
                    f"max_temp={sample['max_temperature_c']} max_power={sample['max_power_draw_w']}",
                    flush=True,
                )
                if elapsed >= 1800:
                    break
                time.sleep(min(60, max(1, 1800 - elapsed)))
            evidence["full_occupancy_seconds"] = round(
                time.monotonic() - occupancy_started, 1
            )
            max_utilization_by_gpu: dict[str, float] = {}
            max_vram_by_gpu: dict[str, float] = {}
            for monitor_sample in monitor_samples:
                for host_data in monitor_sample.get("hosts", {}).values():
                    for gpu_uuid, metrics in (
                        host_data.get("gpu_metrics") or {}
                    ).items():
                        max_utilization_by_gpu[gpu_uuid] = max(
                            max_utilization_by_gpu.get(gpu_uuid, 0.0),
                            float(metrics.get("utilization_percent") or 0),
                        )
                        max_vram_by_gpu[gpu_uuid] = max(
                            max_vram_by_gpu.get(gpu_uuid, 0.0),
                            float(metrics.get("vram_used_mib") or 0),
                        )
            if len(max_utilization_by_gpu) != 20 or any(
                value <= 0 for value in max_utilization_by_gpu.values()
            ):
                raise AcceptanceError(
                    "one or more GPUs never reported active workload utilization"
                )
            evidence["workload_utilization"] = {
                "all_20_gpus_observed_active": True,
                "max_utilization_percent": {
                    key: round(value, 2)
                    for key, value in sorted(max_utilization_by_gpu.items())
                },
                "max_vram_used_mib": {
                    key: round(value, 2)
                    for key, value in sorted(max_vram_by_gpu.items())
                },
            }

            # Stop/start one representative per host and prove unrelated
            # customer containers remain untouched while the GPU returns to mining.
            lifecycle_results: list[dict[str, Any]] = []
            current_mappings = mappings
            current_health = all_fleet_health()
            current_container_ids = {
                item["name"]: item["id"]
                for data in current_health.values()
                for item in data["customer_containers"]
            }
            for spec, instance_id in zip(representative_specs, representative_ids):
                before_other = {
                    other_id: current_container_ids[current_mappings[other_id]["container_name"]]
                    for other_id in instance_ids
                    if other_id != instance_id
                }
                released_uuid = current_mappings[instance_id]["gpu_uuids"][0]
                status, payload = bridge.dashboard_write(
                    "POST",
                    f"/api/v1/instances/{urllib.parse.quote(instance_id)}/stop",
                    {},
                )
                if status not in {200, 202}:
                    raise AcceptanceError("stop request failed")
                stopped = wait_status(bridge, instance_id, {"STOPPED"})
                control = control_state(instance_ids)
                if any(item["instance_id"] == instance_id for item in control["claims"]):
                    raise AcceptanceError("stopped instance retains a GPU claim")
                after_health = all_fleet_health()
                after_ids = {
                    item["name"]: item["id"]
                    for data in after_health.values()
                    for item in data["customer_containers"]
                }
                for other_id, container_id in before_other.items():
                    if after_ids.get(current_mappings[other_id]["container_name"]) != container_id:
                        raise AcceptanceError("stop interrupted an unrelated instance")
                released_miner = "coresome-pearl-" + released_uuid.removeprefix("GPU-")[:8]
                if released_miner not in after_health[spec["host"]]["miners"]:
                    raise AcceptanceError("released GPU did not return to mining")
                billing_stopped = billing_summary(bridge)
                target_open = [
                    item
                    for item in billing_stopped.get("usage") or []
                    if item.get("deployment_id") == instance_id and item.get("open")
                ]
                kinds = {str(item.get("charge_kind")) for item in target_open}
                if "COMPUTE_RUNNING" in kinds or "STOPPED_STORAGE" not in kinds:
                    raise AcceptanceError("stopped billing did not switch to storage-only")
                stopped_csrf = bridge.open_files_session(instance_id)
                status, _, stopped_content = bridge.files_request(
                    instance_id,
                    stopped_csrf,
                    "GET",
                    "download?" + urllib.parse.urlencode({"path": file_names[instance_id]}),
                )
                if status != 200 or stopped_content != file_markers[instance_id]:
                    raise AcceptanceError("workspace file was not retained while stopped")
                status, payload = bridge.dashboard_write(
                    "POST",
                    f"/api/v1/instances/{urllib.parse.quote(instance_id)}/start",
                    {},
                )
                if status not in {200, 202}:
                    raise AcceptanceError("start request failed")
                restarted = wait_status(bridge, instance_id, {"READY"})
                restarted_csrf = bridge.open_files_session(instance_id)
                status, _, restarted_content = bridge.files_request(
                    instance_id,
                    restarted_csrf,
                    "GET",
                    "download?" + urllib.parse.urlencode({"path": file_names[instance_id]}),
                )
                if status != 200 or restarted_content != file_markers[instance_id]:
                    raise AcceptanceError("workspace file changed across stop/start")
                current_mappings = mapping_for(instance_ids)["mappings"]
                current_health = all_fleet_health()
                current_container_ids = {
                    item["name"]: item["id"]
                    for data in current_health.values()
                    for item in data["customer_containers"]
                }
                for other_id, container_id in before_other.items():
                    if current_container_ids.get(current_mappings[other_id]["container_name"]) != container_id:
                        raise AcceptanceError("start interrupted an unrelated instance")
                lifecycle_results.append(
                    {
                        "key": spec["key"],
                        "instance_id": instance_id,
                        "stopped_status": stopped["status"],
                        "restarted_status": restarted["status"],
                        "released_uuid": released_uuid,
                        "miner_restarted_during_stop": released_miner,
                        "persisted_sha256": hashlib.sha256(file_markers[instance_id]).hexdigest(),
                        "unrelated_19_containers_unchanged": True,
                    }
                )
            # Restart one additional instance to exercise the dedicated restart
            # workflow while the other 19 remain untouched.
            restart_spec = next(spec for spec in PLAN if spec["key"] == "r2-02")
            restart_id = deployed_by_key[restart_spec["key"]]["deployment_id"]
            restart_marker = secrets.token_bytes(65536)
            restart_csrf = bridge.open_files_session(restart_id)
            restart_path = f"/phase14-restart-{restart_id[-8:]}.bin"
            bridge.upload_file(restart_id, restart_csrf, restart_path, restart_marker)
            before_restart_mappings = mapping_for(instance_ids)["mappings"]
            before_restart_health = all_fleet_health()
            before_restart_ids = {
                item["name"]: item["id"]
                for data in before_restart_health.values()
                for item in data["customer_containers"]
            }
            before_restart_other = {
                other_id: before_restart_ids[before_restart_mappings[other_id]["container_name"]]
                for other_id in instance_ids
                if other_id != restart_id
            }
            restarted = restart_instance(bridge, restart_id)
            after_restart_csrf = bridge.open_files_session(restart_id)
            status, _, restart_content = bridge.files_request(
                restart_id,
                after_restart_csrf,
                "GET",
                "download?" + urllib.parse.urlencode({"path": restart_path}),
            )
            if status != 200 or restart_content != restart_marker:
                raise AcceptanceError("restart lost workspace data")
            after_restart_mappings = mapping_for(instance_ids)["mappings"]
            after_restart_health = all_fleet_health()
            after_restart_ids = {
                item["name"]: item["id"]
                for data in after_restart_health.values()
                for item in data["customer_containers"]
            }
            for other_id, container_id in before_restart_other.items():
                if after_restart_ids.get(after_restart_mappings[other_id]["container_name"]) != container_id:
                    raise AcceptanceError("restart interrupted an unrelated instance")
            evidence["lifecycle"] = {
                "stop_start": lifecycle_results,
                "restart": {
                    "instance_id": restart_id,
                    "status": restarted["status"],
                    "persisted_sha256": hashlib.sha256(restart_marker).hexdigest(),
                    "unrelated_19_containers_unchanged": True,
                },
            }
            ready = wait_all_ready(bridge, instance_ids, timeout=180)
            mappings = mapping_for(instance_ids)["mappings"]
            current_mappings = mappings
            print("LIFECYCLE_VERIFIED", flush=True)
            record()

            # Release one instance per host first, proving mining returns while
            # the remaining 16 customer containers stay unchanged.
            termination_results: list[dict[str, Any]] = []
            termination_active = list(instance_ids)
            for spec, instance_id in zip(representative_specs, representative_ids):
                before_mapping = mapping_for(termination_active)["mappings"]
                before_health = all_fleet_health()
                before_ids = {
                    item["name"]: item["id"]
                    for data in before_health.values()
                    for item in data["customer_containers"]
                }
                before_other = {
                    other_id: before_ids[before_mapping[other_id]["container_name"]]
                    for other_id in termination_active
                    if other_id != instance_id
                }
                released_uuid = before_mapping[instance_id]["gpu_uuids"][0]
                terminated = terminate_instance(bridge, instance_id)
                created.remove(instance_id)
                termination_active.remove(instance_id)
                after_health = all_fleet_health()
                after_ids = {
                    item["name"]: item["id"]
                    for data in after_health.values()
                    for item in data["customer_containers"]
                }
                for other_id, container_id in before_other.items():
                    if after_ids.get(before_mapping[other_id]["container_name"]) != container_id:
                        raise AcceptanceError("termination interrupted an unrelated instance")
                released_miner = "coresome-pearl-" + released_uuid.removeprefix("GPU-")[:8]
                if released_miner not in after_health[spec["host"]]["miners"]:
                    raise AcceptanceError("terminated GPU did not return to mining")
                termination_results.append(
                    {
                        "key": spec["key"],
                        "instance_id": instance_id,
                        "status": terminated["status"],
                        "released_uuid": released_uuid,
                        "miner_restarted": released_miner,
                        "unrelated_containers_unchanged": True,
                    }
                )
            remaining = [instance_id for instance_id in instance_ids if instance_id in created]
            terminate_many(bridge, remaining)
            for instance_id in remaining:
                created.remove(instance_id)
            evidence["termination"] = termination_results
            print("TERMINATED 20/20", flush=True)

            # Wait for accounting closure, then verify a ten-minute restored
            # mining window with increasing accepted shares on every GPU.
            deadline = time.monotonic() + 180
            while time.monotonic() < deadline:
                summary = billing_summary(bridge)
                if int(summary.get("billable_reservation_count") or 0) == 0 and float(summary.get("open_usage_usd") or 0) == 0:
                    break
                time.sleep(2)
            else:
                raise AcceptanceError("billing usage did not close after termination")
            restored_start_health = all_fleet_health()
            deadline = time.monotonic() + 120
            while time.monotonic() < deadline:
                if all(len(restored_start_health[host]["miners"]) == host_expected[host] for host in HOSTS):
                    break
                time.sleep(2)
                restored_start_health = all_fleet_health()
            else:
                raise AcceptanceError("all miners were not restored after termination")
            accepted_before = {
                item["uuid"]: int(item["accepted"])
                for data in restored_start_health.values()
                for item in data.get("monitor_gpus") or []
            }
            miner_before = {
                name: container_id
                for data in restored_start_health.values()
                for name, container_id in data["miners"].items()
            }
            restore_started = time.monotonic()
            restore_samples: list[dict[str, Any]] = []
            while True:
                elapsed = time.monotonic() - restore_started
                health = all_fleet_health()
                control = control_state()
                if control["active_instances"] != 0 or control["claims"]:
                    raise AcceptanceError("orphan allocation remained during restoration")
                miners = {
                    name: container_id
                    for data in health.values()
                    for name, container_id in data["miners"].items()
                }
                if miners != miner_before or len(miners) != 20:
                    raise AcceptanceError("mining container identities changed during restoration")
                accepted = {
                    item["uuid"]: int(item["accepted"])
                    for data in health.values()
                    for item in data.get("monitor_gpus") or []
                }
                if set(accepted) != set(accepted_before):
                    raise AcceptanceError("GPU monitoring inventory changed during restoration")
                xids = sum(int(data["xid_count"]) for data in health.values())
                if xids:
                    raise AcceptanceError("Xid recorded during mining restoration")
                power_limits = {
                    float(gpu["power_limit"])
                    for data in health.values()
                    for gpu in data["gpus"]
                }
                if power_limits != {320.0}:
                    raise AcceptanceError(f"power limits changed during restoration: {power_limits}")
                restore_samples.append(
                    {
                        "elapsed_s": round(elapsed, 1),
                        "miners": len(miners),
                        "accepted": accepted,
                        "xid_events": xids,
                        "max_temperature_c": max(float(gpu["temperature"]) for data in health.values() for gpu in data["gpus"]),
                        "power_draw_w": [float(gpu["power_draw"]) for data in health.values() for gpu in data["gpus"]],
                    }
                )
                evidence["mining_restoration_monitor"] = {
                    "requested_seconds": 600,
                    "samples": restore_samples,
                }
                record()
                print(
                    f"RESTORE elapsed={int(elapsed)}s miners={len(miners)} xid={xids}",
                    flush=True,
                )
                if elapsed >= 600:
                    break
                time.sleep(min(60, max(1, 600 - elapsed)))
            accepted_after = restore_samples[-1]["accepted"]
            deltas = {
                uuid: accepted_after[uuid] - accepted_before[uuid]
                for uuid in accepted_before
            }
            if any(delta <= 0 for delta in deltas.values()):
                raise AcceptanceError(f"accepted shares did not increase on every GPU: {deltas}")
            evidence["mining_restoration"] = {
                "window_seconds": 600,
                "miner_containers": 20,
                "container_ids_unchanged": True,
                "accepted_share_deltas": deltas,
                "all_gpu_power_limits_w": 320.0,
                "xid_events": 0,
            }
            print("MINING_RESTORED_10_MINUTES", flush=True)

            final_billing = billing_summary(bridge)
            if int(final_billing.get("billable_reservation_count") or 0) != 0 or float(final_billing.get("open_usage_usd") or 0) != 0:
                raise AcceptanceError("open billing remained after all terminations")
            if float(final_billing.get("current_spending_rate_usd") or 0) != 0:
                raise AcceptanceError("billing rate did not return to zero")
            time.sleep(15)
            repeated_billing = billing_summary(bridge)
            if (
                repeated_billing["paid_balance_usd"] != final_billing["paid_balance_usd"]
                or repeated_billing["open_usage_usd"] != final_billing["open_usage_usd"]
            ):
                raise AcceptanceError("idle billing reconciliation was not idempotent")
            db_finance = financial_database_state(instance_ids, owner_user_id)
            if any(item["stopped_at"] is None for item in db_finance["snapshots"]):
                raise AcceptanceError("an acceptance usage snapshot remains open")
            if any(not item["billed"] for item in db_finance["snapshots"]):
                raise AcceptanceError("an acceptance usage snapshot remains unbilled")
            if db_finance["counts"] != opening_finance["counts"]:
                raise AcceptanceError(f"payment or invoice records changed: {db_finance['counts']}")
            final_balance_decimal = Decimal(str(final_billing["paid_balance_usd"]))
            final_balance = float(final_balance_decimal)
            run_spend_decimal = opening_paid_balance - final_balance_decimal
            cumulative_spend_decimal = prior_acceptance_spend + run_spend_decimal
            run_spend = float(run_spend_decimal)
            cumulative_spend = float(cumulative_spend_decimal)
            if final_balance_decimal < reserve_balance:
                raise AcceptanceError(
                    f"final paid balance ${final_balance:.8f} crossed the "
                    f"${reserve_balance:.2f} reserve"
                )
            if run_spend_decimal > usable_test_budget + Decimal("0.000001"):
                raise AcceptanceError(
                    f"acceptance run spent ${run_spend:.8f}, exceeding the available "
                    f"${usable_test_budget:.8f} test budget"
                )
            if cumulative_spend_decimal > authorized_ceiling + Decimal("0.000001"):
                raise AcceptanceError(
                    f"authorized ${authorized_ceiling:.2f} acceptance ceiling was "
                    f"exceeded: ${cumulative_spend:.8f}"
                )
            snapshot_cost = sum(float(item["cost_usd"]) for item in db_finance["snapshots"])
            snapshot_cost_units = sum(int(item["cost_units"]) for item in db_finance["snapshots"])
            meter_by_id = {
                item["usage_interval_id"]: item for item in db_finance["meters"]
            }
            for snapshot in db_finance["snapshots"]:
                expected_units = int(snapshot["cost_units"])
                meter = meter_by_id.get(snapshot["usage_interval_id"])
                if expected_units:
                    if meter is None:
                        raise AcceptanceError("usage snapshot has no real usage meter")
                    if (
                        int(meter["charged_units"]) != expected_units
                        or int(meter["last_cost_units"]) != expected_units
                    ):
                        raise AcceptanceError("usage meter does not match the finalized snapshot")
                elif meter is not None and int(meter["charged_units"]) != 0:
                    raise AcceptanceError("zero-cost snapshot has a nonzero usage meter")
            ledger_balance_units = int(db_finance["owner_ledger_net_units"])
            expected_units = round(final_balance * 100_000_000)
            if abs(ledger_balance_units - expected_units) > 2:
                raise AcceptanceError("final wallet balance does not match real-credit ledger")
            opening_units = int(opening_finance["owner_ledger_net_units"])
            if opening_units - snapshot_cost_units != ledger_balance_units:
                raise AcceptanceError(
                    "final wallet does not reconcile exactly to finalized usage costs"
                )
            if int(db_finance["snapshot_ledger_net_units"]) != -snapshot_cost_units:
                raise AcceptanceError("paid ledger charges do not equal finalized usage costs")
            if (
                int(db_finance["snapshot_ledger_unique_idempotency_keys"])
                != int(db_finance["snapshot_ledger_entry_count"])
            ):
                raise AcceptanceError("duplicate usage ledger idempotency key detected")
            minimum_balance = db_finance.get("snapshot_ledger_min_balance_after_units")
            if minimum_balance is not None and int(minimum_balance) < 0:
                raise AcceptanceError("an acceptance ledger entry recorded a negative balance")
            evidence["financial_reconciliation"] = {
                "opening_paid_balance_for_this_run_usd": opening["paid_balance_usd"],
                "opening_promotional_balance_usd": opening["promotional_balance_usd"],
                "final_paid_balance_usd": final_balance,
                "final_promotional_balance_usd": final_billing["promotional_balance_usd"],
                "run_spend_usd": run_spend,
                "cumulative_phase14_spend_usd": cumulative_spend,
                "prior_acceptance_spend_usd": float(prior_acceptance_spend),
                "authorized_budget_usd": float(authorized_ceiling),
                "reserve_balance_usd": float(reserve_balance),
                "usage_snapshot_count": len(db_finance["snapshots"]),
                "usage_snapshot_cost_usd": snapshot_cost,
                "usage_snapshot_cost_units": snapshot_cost_units,
                "real_usage_meter_rows": len(db_finance["meters"]),
                "real_ledger_net_units": ledger_balance_units,
                "opening_owner_ledger_units": opening_units,
                "ledger_usage_entries": db_finance["snapshot_ledger_entry_count"],
                "ledger_idempotency_keys_unique": True,
                "exact_ledger_to_usage_reconciliation": True,
                "minimum_balance_after_units": minimum_balance,
                "payment_and_invoice_counts_unchanged": True,
                "idempotent_idle_reconciliation": True,
            }
            evidence["final_control_state"] = control_state()
            evidence["passed"] = True
            print(
                f"ACCEPTANCE_PASSED cumulative_spend={cumulative_spend} final_balance={final_balance}",
                flush=True,
            )
            return 0

        if args.mode == "partial":
            partial_specs = [next(spec for spec in PLAN if spec["host"] == host) for host in HOSTS]
            partial_ids: list[str] = []
            partial_results: list[dict[str, Any]] = []
            for spec in partial_specs:
                offer = offer_for(spec, offers)
                deployed = deploy_spec(bridge, spec, offer, key_id)
                partial_ids.append(deployed["deployment_id"])
                created.append(deployed["deployment_id"])
                partial_results.append({**spec, **deployed})
            ready = wait_all_ready(bridge, partial_ids)
            during = all_fleet_health()
            for spec, result in zip(partial_specs, partial_results):
                host = spec["host"]
                before_ids = baseline[host]
                during_ids = during[host]["miners"]
                removed = sorted(set(before_ids) - set(during_ids))
                unchanged = sorted(
                    name for name in set(before_ids) & set(during_ids)
                    if before_ids[name] == during_ids[name]
                )
                if len(removed) != 1 or len(unchanged) != len(before_ids) - 1:
                    raise AcceptanceError(f"partial allocation did not preserve miners on {host}")
                result["removed_miner"] = removed[0]
                result["preserved_miners"] = len(unchanged)
                result["status"] = ready[result["deployment_id"]]["status"]
            evidence["partial_single_gpu"] = partial_results
            for item in list(partial_results):
                terminate_instance(bridge, item["deployment_id"])
                created.remove(item["deployment_id"])
            deadline = time.monotonic() + 120
            while time.monotonic() < deadline:
                restored = baseline_miners()
                if all(len(restored[host]) == len(baseline[host]) for host in HOSTS):
                    break
                time.sleep(2)
            else:
                raise AcceptanceError("partial allocations did not restore mining")

            rig2_offer = next(
                offer for offer in offers
                if offer["model"] == "NVIDIA GeForce RTX 4090"
                and offer["location"] == "Bistrița, Romania"
            )
            query = urllib.parse.urlencode(
                {"offer_id": rig2_offer["id"], "template_id": "ubuntu-cuda", "gpu_count": 4, "storage_gb": 80}
            )
            qstatus, priced, _ = bridge.call("GET", f"/api/v1/public/pricing/quote?{query}")
            if qstatus != 200:
                raise AcceptanceError(f"Rig 2 four-GPU quote failed HTTP {qstatus}")
            status, payload = bridge.dashboard_write(
                "POST",
                "/api/v1/instances",
                {
                    "name": "phase14-rig2-four-gpu",
                    "offer_id": rig2_offer["id"],
                    "template_id": "ubuntu-cuda",
                    "gpu_count": 4,
                    "storage_gb": 80,
                    "vcpus": priced["configuration"]["vcpus"],
                    "memory_mb": priced["configuration"]["memory_mb"],
                    "expected_vcpus": priced["configuration"]["vcpus"],
                    "expected_memory_mb": priced["configuration"]["memory_mb"],
                    "ssh_key_id": key_id,
                    "expected_pricing_version": priced["pricing_version"],
                    "expected_policy_version": priced["policy_version"],
                    "expected_hourly_usd": priced["totals"]["per_hour_usd"],
                    "env": {},
                },
                idempotency_key="phase14-rig2-four-gpu-" + secrets.token_hex(10),
            )
            if status not in {200, 202}:
                raise AcceptanceError(f"Rig 2 four-GPU deployment failed HTTP {status}")
            deployment_id = str(payload["id"])
            created.append(deployment_id)
            ready_four = wait_status(bridge, deployment_id, {"READY"}, timeout=360)
            during = fleet_health("rig2")
            removed = sorted(set(baseline["rig2"]) - set(during["miners"]))
            preserved = sorted(
                name for name in set(baseline["rig2"]) & set(during["miners"])
                if baseline["rig2"][name] == during["miners"][name]
            )
            if len(removed) != 4 or len(preserved) != 1:
                raise AcceptanceError("Rig 2 four-GPU test did not preserve its fifth miner")
            evidence["rig2_four_gpu_preservation"] = {
                "deployment_id": deployment_id,
                "gpu_count": ready_four["gpu"]["count"],
                "removed_miners": removed,
                "preserved_fifth_miner": preserved[0],
                "preserved_miner_id": baseline["rig2"][preserved[0]],
            }
            terminate_instance(bridge, deployment_id)
            created.remove(deployment_id)
            restored = baseline_miners()["rig2"]
            preserved_name = preserved[0]
            if (
                set(restored) != set(baseline["rig2"])
                or restored.get(preserved_name) != baseline["rig2"].get(preserved_name)
            ):
                raise AcceptanceError("Rig 2 four-GPU termination changed the preserved fifth miner")
            evidence["partial_final_miners_restored"] = True
            evidence["passed"] = True
            return 0

        raise AcceptanceError("full mode is not enabled in this build")
    except BaseException as error:
        evidence["error"] = f"{type(error).__name__}: {str(error)[:500]}"
        raise
    finally:
        cleanup: dict[str, str] = {}
        pending_cleanup = list(reversed(created))
        if pending_cleanup:
            try:
                terminated = terminate_many(
                    bridge, pending_cleanup, allow_failed=True
                )
                cleanup.update(
                    {
                        deployment_id: str(item.get("status") or "TERMINATED")
                        for deployment_id, item in terminated.items()
                    }
                )
            except Exception as cleanup_error:
                for deployment_id in pending_cleanup:
                    cleanup[deployment_id] = f"error:{type(cleanup_error).__name__}"
        # A response may time out after the server committed the deployment.
        # The run starts from zero active instances, so discover any active
        # phase14 acceptance lease that never made it into ``created``.
        time.sleep(3)
        try:
            list_status, instances_payload, _ = bridge.call(
                "GET", "/api/v1/instances", timeout=30
            )
            if list_status == 200:
                orphans: list[str] = []
                for item in instances_payload.get("instances") or []:
                    deployment_id = str(item.get("id") or "")
                    name = str(item.get("name") or "")
                    if (
                        deployment_id
                        and deployment_id not in created
                        and item.get("status") not in {"TERMINATED", "FAILED"}
                        and name.startswith("phase14-")
                    ):
                        orphans.append(deployment_id)
                if orphans:
                    terminated_orphans = terminate_many(bridge, orphans)
                    cleanup.update(
                        {
                            deployment_id: str(item.get("status") or "TERMINATED")
                            for deployment_id, item in terminated_orphans.items()
                        }
                    )
        except Exception as cleanup_error:
            cleanup["orphan_discovery"] = f"error:{type(cleanup_error).__name__}"
        # Do not report a completed cleanup while any authoritative control
        # claim or active instance remains. Retry termination discovery once
        # more through the orphan branch above if necessary.
        try:
            cleanup_deadline = time.monotonic() + 300
            while time.monotonic() < cleanup_deadline:
                cleanup_control = control_state()
                if (
                    cleanup_control["active_instances"] == 0
                    and not cleanup_control["claims"]
                ):
                    cleanup["control_state"] = "clean"
                    break
                time.sleep(3)
            else:
                cleanup["control_state"] = "not_clean"
        except Exception as cleanup_error:
            cleanup["control_state"] = (
                f"error:{type(cleanup_error).__name__}"
            )
        if key_id:
            try:
                revoke_ssh_key(bridge, key_id)
                cleanup["ssh_key"] = "revoked"
            except Exception as cleanup_error:
                cleanup["ssh_key"] = f"error:{type(cleanup_error).__name__}"
        evidence["cleanup"] = cleanup
        evidence["finished_at"] = int(time.time())
        record()
        shutil.rmtree(temporary, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
