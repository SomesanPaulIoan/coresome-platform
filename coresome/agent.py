from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import secrets
import shutil
import signal
import ssl
import subprocess
import tarfile
import tempfile
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

from . import __version__
from .common import load_json, redact, run, utc_now
from .inventory import collect_host_inventory
from .model_cache import HostModelCache, ModelCacheError
from .state import AgentState
from .workloads import InstancesManager, WorkloadError

LOG = logging.getLogger("coresome.agent")

VERSION_RE = re.compile(r"^[0-9A-Za-z][0-9A-Za-z._-]{0,63}$")


class AgentHTTPError(RuntimeError):
    pass


class Agent:
    def __init__(self, config: dict[str, Any], config_path: str) -> None:
        self.config = config
        self.config_path = config_path
        self.host_id = str(config["host_id"])
        self.control_url = str(config["control_url"]).rstrip("/")
        self.state = AgentState(config["state_file"])
        self.workloads = InstancesManager(config, self.state)
        self.model_cache = self.workloads.model_cache
        self.stop_event = threading.Event()
        self.ssl_context = ssl.create_default_context(cafile=config["ca_file"])
        self.ssl_context.load_cert_chain(
            config["certificate_file"], config["private_key_file"]
        )
        runtime = self.state.snapshot().get("runtime", {})
        self.heartbeat_interval = float(
            runtime.get(
                "heartbeat_interval_s",
                config.get("heartbeat_interval_s", 5),
            )
        )
        self.poll_interval = float(
            runtime.get(
                "poll_interval_s",
                config.get("poll_interval_s", 1),
            )
        )
        self.config_lock = threading.Lock()
        self.model_cache_sync_lock = threading.Lock()
        self.model_cache_sync_thread: threading.Thread | None = None

    def request(
        self,
        method: str,
        path: str,
        body: dict[str, Any] | None = None,
        *,
        timeout: float = 20,
    ) -> dict[str, Any] | None:
        data = None
        headers = {
            "Accept": "application/json",
            "X-Coresome-Nonce": secrets.token_hex(16),
            "X-Coresome-Timestamp": str(int(time.time())),
        }
        if body is not None:
            data = json.dumps(body).encode("utf-8")
            headers["Content-Type"] = "application/json"
        request = urllib.request.Request(
            self.control_url + path,
            data=data,
            headers=headers,
            method=method,
        )
        try:
            with urllib.request.urlopen(
                request, context=self.ssl_context, timeout=timeout
            ) as response:
                raw = response.read()
                if not raw:
                    return None
                return json.loads(raw.decode("utf-8"))
        except urllib.error.HTTPError as error:
            raw = error.read().decode("utf-8", errors="replace")
            raise AgentHTTPError(
                f"HTTP {error.code}: {redact(raw, 1000)}"
            ) from error
        except (urllib.error.URLError, TimeoutError, OSError) as error:
            raise AgentHTTPError(str(error)) from error

    def download_release(self, version: str) -> bytes:
        request = urllib.request.Request(
            self.control_url + f"/api/v1/agent/releases/{version}",
            method="GET",
        )
        try:
            with urllib.request.urlopen(
                request, context=self.ssl_context, timeout=120
            ) as response:
                return response.read()
        except urllib.error.HTTPError as error:
            raise AgentHTTPError(f"HTTP {error.code} downloading release") from error

    def heartbeat_once(self) -> None:
        with self.config_lock:
            cfg = {
                **self.config,
                "heartbeat_interval_s": self.heartbeat_interval,
                "poll_interval_s": self.poll_interval,
                "agent_version": __version__,
            }
        payload = collect_host_inventory(cfg)
        payload["instances"] = self.workloads.collect_instance_metrics()
        payload["local_claims"] = self.workloads.local_claims()
        payload["storage"] = self.workloads.storage_inventory(
            int(payload["disk_total_bytes"]),
            int(payload["disk_available_bytes"]),
            model_cache_bytes=int(
                self.model_cache.verify(full=False).get("used_bytes") or 0
            ),
        )
        payload["model_cache"] = self.model_cache.verify(full=False)
        response = self.request(
            "POST",
            "/api/v1/agent/heartbeat",
            payload,
            timeout=20,
        )
        if response:
            heartbeat = max(
                1.0,
                min(float(response.get("heartbeat_interval_s", 5)), 60.0),
            )
            poll = max(
                0.25,
                min(float(response.get("poll_interval_s", 1)), 30.0),
            )
            with self.config_lock:
                self.heartbeat_interval = heartbeat
                self.poll_interval = poll
            self.state.mutate(
                lambda data: data["runtime"].update(
                    {
                        "heartbeat_interval_s": heartbeat,
                        "poll_interval_s": poll,
                        "last_heartbeat_success": time.time(),
                    }
                )
            )

    def heartbeat_loop(self) -> None:
        while not self.stop_event.is_set():
            try:
                # Enforcement is local and idempotent: a manually restarted
                # miner must not remain active on a claimed GPU.
                self.workloads.ensure_miners_disabled_for_claims()
                self.workloads.prune_expired_access_keys()
            except Exception as error:
                LOG.warning(
                    "claimed-GPU mining enforcement failed: %s",
                    redact(str(error), 500),
                )
            try:
                self.heartbeat_once()
            except Exception as error:
                LOG.warning("heartbeat failed: %s", redact(str(error), 500))
            try:
                # Customer reconciliation is deliberately local. A control-plane
                # outage must not prevent an already-reserved workload from
                # recovering, and it must never restart mining on claimed GPUs.
                reconciliation = self.workloads.reconcile_running_containers()
                if reconciliation["restarted"] or reconciliation["errors"]:
                    LOG.info(
                        "running-container reconciliation: %s",
                        json.dumps(reconciliation, sort_keys=True),
                    )
            except Exception as error:
                LOG.warning(
                    "local reconciliation failed: %s",
                    redact(str(error), 500),
                )
            with self.config_lock:
                interval = self.heartbeat_interval
            self.stop_event.wait(interval)

    def command_loop(self) -> None:
        while not self.stop_event.is_set():
            try:
                command = self.request(
                    "POST",
                    "/api/v1/agent/commands/claim",
                    {},
                    timeout=float(self.config.get("claim_wait_s", 10)) + 5,
                )
                if command is None:
                    with self.config_lock:
                        delay = self.poll_interval
                    self.stop_event.wait(delay)
                    continue
                self._handle_command(command)
            except Exception as error:
                LOG.warning("command loop error: %s", redact(str(error), 500))
                self.stop_event.wait(2)

    def _handle_command(self, command: dict[str, Any]) -> None:
        command_id = str(command["id"])
        idempotency_key = str(command["idempotency_key"])
        cached = self.state.processed(idempotency_key)
        if cached:
            LOG.info("replaying cached result for %s", idempotency_key)
            self._report_result(
                command_id,
                bool(cached["success"]),
                cached.get("result") or {},
                cached.get("error"),
            )
            return
        try:
            result = self._execute(command)
            success = True
            error = None
        except Exception as exc:
            LOG.exception("command %s (%s) failed", command_id, command["kind"])
            result = {}
            success = False
            error = redact(str(exc), 4000)
        self.state.record_processed(
            idempotency_key,
            command_id,
            success,
            result,
            error,
        )
        self._report_result(command_id, success, result, error)

    def _report_result(
        self,
        command_id: str,
        success: bool,
        result: dict[str, Any],
        error: str | None,
    ) -> None:
        delay = 1.0
        for attempt in range(8):
            try:
                self.request(
                    "POST",
                    f"/api/v1/agent/commands/{command_id}/result",
                    {
                        "success": success,
                        "result": result,
                        "error": error,
                    },
                    timeout=30,
                )
                return
            except Exception as exc:
                LOG.warning(
                    "result submission attempt %s failed: %s",
                    attempt + 1,
                    redact(str(exc), 300),
                )
                self.stop_event.wait(delay)
                delay = min(delay * 2, 10)
        raise AgentHTTPError(f"could not submit result for {command_id}")

    def _execute(self, command: dict[str, Any]) -> dict[str, Any]:
        kind = command["kind"]
        payload = command["payload"]
        if kind == "prepare_gpus":
            return self.workloads.prepare_gpus(payload)
        if kind == "provision_instance":
            return self.workloads.provision_instance(payload)
        if kind == "cleanup_allocation":
            return self.workloads.cleanup_allocation(
                payload, terminated=False
            )
        if kind == "terminate_instance":
            return self.workloads.terminate_instance(payload)
        if kind == "stop_instance":
            return self.workloads.stop_instance(payload)
        if kind == "start_instance":
            return self.workloads.start_instance(payload)
        if kind == "instance_logs":
            return self.workloads.container_logs(payload)
        if kind == "install_access_key":
            return self.workloads.install_access_key(payload)
        if kind == "revoke_access_key":
            return self.workloads.revoke_access_key(payload)
        if kind == "update_agent_config":
            return self._update_config(payload)
        if kind == "stage_agent_update":
            return self._stage_update(payload)
        if kind == "model_cache_sync":
            cache_ids = [
                str(item) for item in payload.get("cache_ids") or []
            ]
            if self.workloads.has_active_workloads():
                raise WorkloadError(
                    "model cache sync deferred while customer compute is active"
                )
            if not self.model_cache_sync_lock.acquire(blocking=False):
                raise WorkloadError("a model cache sync is already running")

            def run_sync() -> None:
                try:
                    mounts = self.model_cache.ensure(cache_ids)
                    LOG.info(
                        "model cache sync completed: %s",
                        json.dumps(
                            {
                                "cache_ids": cache_ids,
                                "mounted": [item.get("cache_id") for item in mounts],
                            },
                            sort_keys=True,
                        ),
                    )
                except Exception as error:
                    LOG.warning(
                        "model cache sync failed: %s",
                        redact(str(error), 500),
                    )
                finally:
                    self.model_cache_sync_lock.release()

            self.model_cache_sync_thread = threading.Thread(
                target=run_sync,
                name="coresome-model-cache-sync",
                daemon=True,
            )
            self.model_cache_sync_thread.start()
            return {
                "state": "started",
                "cache_ids": cache_ids,
                "report": self.model_cache.verify(full=False),
            }
        if kind == "model_cache_verify":
            return self.model_cache.verify(
                full=bool(payload.get("full") or False)
            )
        if kind == "model_cache_cleanup":
            return self.model_cache.evict(
                [str(item) for item in payload.get("cache_ids") or []],
                active_cache_ids=self.workloads.active_model_cache_ids(),
            )
        raise WorkloadError(f"unsupported command kind: {kind}")

    def model_cache_loop(self) -> None:
        if not bool(self.config.get("model_cache_auto_sync", True)):
            return
        delay = max(
            30.0,
            float(self.config.get("model_cache_auto_interval_s", 300)),
        )
        self.stop_event.wait(
            max(5.0, float(self.config.get("model_cache_auto_initial_delay_s", 60)))
        )
        while not self.stop_event.is_set():
            try:
                # Pre-download one approved artifact set only while no customer
                # compute container is active. The downloader is rate-limited
                # and checks both its own budget and physical free headroom.
                if (
                    not self.workloads.has_active_workloads()
                    and self.model_cache_sync_lock.acquire(blocking=False)
                ):
                    try:
                        report = self.model_cache.verify(full=False)
                        ready = {
                            entry["cache_id"]
                            for entry in report.get("entries", [])
                            if entry.get("state") == "ready"
                        }
                        missing = [
                            entry["cache_id"]
                            for entry in report.get("entries", [])
                            if entry["cache_id"] not in ready
                        ]
                        if missing:
                            self.model_cache.ensure([missing[0]])
                    finally:
                        self.model_cache_sync_lock.release()
            except (ModelCacheError, OSError) as error:
                LOG.warning(
                    "scheduled model cache sync deferred: %s",
                    redact(str(error), 300),
                )
            self.stop_event.wait(delay)

    def _update_config(self, payload: dict[str, Any]) -> dict[str, Any]:
        heartbeat = max(
            1.0, min(float(payload.get("heartbeat_interval_s", 5)), 60.0)
        )
        poll = max(
            0.25, min(float(payload.get("poll_interval_s", 1)), 30.0)
        )
        with self.config_lock:
            self.heartbeat_interval = heartbeat
            self.poll_interval = poll
        self.state.mutate(
            lambda data: data["runtime"].update(
                {
                    "heartbeat_interval_s": heartbeat,
                    "poll_interval_s": poll,
                    "config_updated_at": utc_now(),
                }
            )
        )
        return {
            "updated_at": utc_now(),
            "heartbeat_interval_s": heartbeat,
            "poll_interval_s": poll,
        }

    def _stage_update(self, payload: dict[str, Any]) -> dict[str, Any]:
        version = str(payload.get("version") or "")
        expected_hash = str(payload.get("sha256") or "").lower()
        if not VERSION_RE.fullmatch(version) or len(expected_hash) != 64:
            raise WorkloadError("invalid agent release metadata")
        archive = self.download_release(version)
        actual_hash = hashlib.sha256(archive).hexdigest()
        if actual_hash != expected_hash:
            raise WorkloadError("agent release checksum mismatch")
        releases_dir = Path(
            self.config.get("agent_releases_dir", "/opt/coresome/releases")
        )
        releases_dir.mkdir(parents=True, exist_ok=True)
        target = releases_dir / version
        temporary = Path(tempfile.mkdtemp(prefix=f".{version}.", dir=releases_dir))
        try:
            archive_path = temporary / "release.tar.gz"
            archive_path.write_bytes(archive)
            with tarfile.open(archive_path, "r:gz") as tar:
                for member in tar.getmembers():
                    member_path = Path(member.name)
                    if member_path.is_absolute() or ".." in member_path.parts:
                        raise WorkloadError("unsafe path in agent release")
                    if member.issym() or member.islnk() or member.isdev():
                        raise WorkloadError("links/devices are forbidden in agent release")
                tar.extractall(temporary, filter="data")
            entrypoint = temporary / "agent-entrypoint.py"
            if not entrypoint.is_file():
                raise WorkloadError("agent release lacks entrypoint")
            archive_path.unlink(missing_ok=True)
            for python_file in temporary.rglob("*.py"):
                compile(
                    python_file.read_text(encoding="utf-8"),
                    str(python_file),
                    "exec",
                )
            if target.exists():
                shutil.rmtree(target)
            temporary.rename(target)
        except BaseException:
            if temporary.exists():
                shutil.rmtree(temporary, ignore_errors=True)
            raise
        current = Path(self.config.get("agent_current_link", "/opt/coresome/current"))
        replacement = current.with_name(f".current-{version}")
        try:
            replacement.unlink(missing_ok=True)
        except IsADirectoryError:
            shutil.rmtree(replacement)
        replacement.symlink_to(target)
        os.replace(replacement, current)
        result = run(
            [
                "systemd-run",
                "--unit=coresome-agent-updater",
                "--on-active=2s",
                "/usr/bin/systemctl",
                "restart",
                "coresome-agent.service",
            ],
            timeout=15,
        )
        if result.returncode != 0:
            raise WorkloadError(
                f"failed to schedule agent restart: {redact(result.stderr, 500)}"
            )
        return {
            "version": version,
            "sha256": actual_hash,
            "staged_at": utc_now(),
        }

    def run(self) -> None:
        report = self.workloads.reconcile_local()
        LOG.info("local reconciliation: %s", json.dumps(report, sort_keys=True))
        heartbeat = threading.Thread(
            target=self.heartbeat_loop,
            name="coresome-agent-heartbeat",
            daemon=True,
        )
        heartbeat.start()
        cache_thread = threading.Thread(
            target=self.model_cache_loop,
            name="coresome-model-cache",
            daemon=True,
        )
        cache_thread.start()
        self.command_loop()
        heartbeat.join(timeout=5)

    def stop(self) -> None:
        self.stop_event.set()


def main() -> int:
    logging.basicConfig(
        level=os.environ.get("CORESOME_LOG_LEVEL", "INFO"),
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    config_path = os.environ.get(
        "CORESOME_AGENT_CONFIG", "/etc/coresome-agent/config.json"
    )
    config = load_json(Path(config_path))
    if not isinstance(config, dict):
        raise RuntimeError(f"invalid agent config: {config_path}")
    agent = Agent(config, config_path)

    def handle_signal(_signum: int, _frame: object) -> None:
        agent.stop()

    signal.signal(signal.SIGTERM, handle_signal)
    signal.signal(signal.SIGINT, handle_signal)
    agent.run()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

