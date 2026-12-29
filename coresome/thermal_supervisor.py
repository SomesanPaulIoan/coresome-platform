"""Privileged, foreground mining verification. No online API or power writes."""

from __future__ import annotations

import argparse
import hashlib
import json
import logging
import os
import re
import signal
import subprocess
import time
from pathlib import Path

from . import thermal_host as h
from . import thermal_review as review
from .common import atomic_write_json, load_json
from .power_profiles import UUID

LOG = logging.getLogger("thermal.review")
SHARES = Path("/var/lib/coresome/gpu-monitor/state.json")


def _unit(uid):
    return "coresome-miner@" + uid + ".service"


def _state(uid):
    data = load_json(h.RUNTIME / "state.json", {})
    if data.get("boot") != h.BOOT.read_text().strip():
        raise ValueError("Missing or previous-boot controller state")
    return data, data["boards"][uid]


def _write(data, *, durable=False):
    if durable:
        atomic_write_json(h.STATE, data)
    atomic_write_json(h.RUNTIME / "state.json", data)


def _identity(uid):
    cfg = load_json(h.CONFIG)
    owner = h.ownership(cfg).get(uid, {})
    if (
        uid in load_json(Path(cfg["state_file"]))["gpu_claims"]
        or owner.get("role") == "ai"
    ):
        raise ValueError("GPU has an allocation")
    return owner.get("container")


def _services(uid):
    for service in ("coresome-thermal.service", "coresome-thermal-guard.timer"):
        if h._run("/usr/bin/systemctl", "is-active", service).strip() != "active":
            raise ValueError("Thermal protection unavailable")
    if (
        h._run(
            "/usr/bin/systemctl",
            "show",
            "coresome-thermal-guard.service",
            "-p",
            "Result",
            "--value",
        ).strip()
        != "success"
    ):
        raise ValueError("Thermal guard has failed")
    if h._run("/usr/bin/systemctl", "is-enabled", _unit(uid)).strip() != "enabled":
        raise ValueError("Mining not enabled for this GPU")
    if "allow-miner" not in h._run(
        "/usr/bin/systemctl", "show", _unit(uid), "-p", "ExecCondition"
    ):
        raise ValueError("Miner admission gate missing")


def _audit(uid, row, live, kind, ticket, incident, **detail):
    event = h.event(row, live, live["role"], time.time(), kind, kind.replace("_", " "))
    event.update(review_id=incident, ticket=ticket, **detail)
    LOG.warning(
        "GPU %s %s", hashlib.sha256(uid.encode()).hexdigest()[:12], json.dumps(event)
    )


def _valid(row, live, uid, now):
    trial = row.get("trial")
    return bool(
        trial
        and row.get("inspection")
        and row["review_id"] == trial["id"]
        and row["review_id"] == live.get("review_id")
        and h.authorized(uid, trial["id"])
        and live.get("status") == "inspection"
        and live.get("blocked")
        and live.get("isolate")
        and h.ENABLED.exists()
        and 0 <= now - row["at"] <= review.MAX_GAP
        and 0 <= now - trial["seen"] <= review.LEASE_SECONDS
        and 0 <= now - trial["started"] < review.TIMEOUT
        and review.safe_floor(live, live["limits"])
    )


def consume_start(uid):
    """Only systemd's existing ExecCondition can consume the one-shot start."""
    with h.lock():
        data, row = _state(uid)
        live = h.snapshot().get(uid, {})
        if not _valid(row, live, uid, time.monotonic()) or row["trial"].get("consumed"):
            return False
        if _identity(uid) or live.get("role") != "idle":
            return False
        row["trial"]["consumed"] = True
        _write(data)
        return True


def _arm(uid, incident, ticket):
    if not UUID.fullmatch(uid) or not re.fullmatch("[a-f0-9]{32}", incident):
        raise ValueError("Require exact GPU UUID and current review ID")
    if not re.fullmatch(r"[a-zA-Z0-9._-]{5,64}", ticket):
        raise ValueError("Require operator review reference")
    _services(uid)
    if (
        h._run(
            "/usr/bin/systemctl", "show", _unit(uid), "-p", "ActiveState", "--value"
        ).strip()
        != "inactive"
    ):
        raise ValueError("Miner must be inactive")
    current = h.query(uuid=uid)[uid]
    with h.lock():
        data, row = _state(uid)
        live = h.snapshot().get(uid, {})
        durable = load_json(h.STATE)["boards"][uid]
        if (
            row.get("review_id") != incident
            or durable.get("review_id") != incident
            or not durable.get("inspection")
            or durable.get("trial")
        ):
            raise ValueError("No matching isolated excursion")
        reason = review.review_reason(
            row,
            live,
            time.monotonic(),
            owned=bool(_identity(uid)),
            permitted=h.authorized(uid, incident),
        )
        if reason:
            raise ValueError(reason)
        if (
            not review.safe_floor(current, live["limits"])
            or current["minimum"] != row["cap"]
            or current["core"] >= live["limits"]["recover"]
        ):
            raise ValueError("Minimum-power idle readback failed")
        now = time.monotonic()
        row["trial"] = {
            "id": incident,
            "ticket": ticket,
            "started": now,
            "seen": now,
            "wall": time.time(),
            "floor": row["cap"],
            "peak": current["core"],
            "samples": 0,
        }
        _audit(uid, row, live, "review_started", ticket, incident)
        _write(data, durable=True)


def _sample(uid, incident):
    _services(uid)
    container = _identity(uid)
    share = (
        load_json(SHARES, {}).get("gpus", {}).get(uid, {}).get("last_accepted_epoch")
    )
    r = h.query(uuid=uid)[uid]
    print(
        json.dumps(
            {
                "at": time.time(),
                "core": r["core"],
                "fan": r["fan"],
                "draw": r["draw"],
                "enforced": r["enforced"],
            }
        ),
        flush=True,
    )
    with h.lock():
        data, row = _state(uid)
        live = h.snapshot().get(uid, {})
        now = time.monotonic()
        if not _valid(row, live, uid, now) or row["review_id"] != incident:
            raise ValueError("Controller or trial authorization lost")
        trial = row["trial"]
        if not trial.get("consumed"):
            raise ValueError("Miner did not consume its one-shot permit")
        ready = review.observe(trial, r, live["limits"], now, container, share)
        if ready and live["role"] == "mining" and share <= time.time():
            # Leave admission fenced until the next authoritative controller
            # tick. Discard all idle/trial recovery credit before normal ramp.
            row.update(
                remote_passed_at=time.time(), inspection=False, urgent_latch=True
            )
            for k in ("trial", "review_id", "cool", "admission_since"):
                row.pop(k, None)
            _audit(
                uid,
                row,
                live,
                "review_passed",
                trial["ticket"],
                incident,
                peak=trial["peak"],
                samples=trial["samples"],
                accepted_at=share,
                loaded_seconds=round(now - trial["loaded"], 2),
            )
            _write(data, durable=True)
            return True
        _write(data)
    return False


def _abort(uid, incident, ticket, *, cause="operator_cancelled"):
    # Request a stop even if state storage or telemetry has become unreadable.
    try:
        try:
            owner = h.ownership(load_json(h.CONFIG)).get(uid, {})
        except (OSError, KeyError, TypeError, ValueError, subprocess.SubprocessError):
            owner = {}
        h.abort_miner(uid, owner)
    finally:
        with h.lock():
            data, row = _state(uid)
            if row.get("review_id") == incident:
                live = h.snapshot().get(uid, {"role": row.get("role", "idle")})
                trial = row.get("trial", {})
                review.fail(row, "Verification aborted. Physical inspection required")
                _audit(
                    uid,
                    row,
                    live,
                    "review_aborted",
                    ticket,
                    incident,
                    cause=cause,
                    samples=trial.get("samples"),
                    peak=trial.get("peak"),
                )
                _write(data, durable=True)


def run(uid, incident, ticket):
    if os.geteuid() != 0 or not h.ENABLED.exists():
        raise PermissionError(
            "Requires the active host thermal service and operator privileges"
        )
    try:
        _arm(uid, incident, ticket)
    except Exception as exc:
        LOG.warning(
            "Review denied for %s (%s)",
            hashlib.sha256(uid.encode()).hexdigest()[:12],
            type(exc).__name__,
        )
        raise
    try:
        h._run("/usr/bin/systemctl", "start", _unit(uid), timeout=3)
        while True:
            start = time.monotonic()
            if _sample(uid, incident):
                return
            time.sleep(max(0, 1 - (time.monotonic() - start)))
    except BaseException as exc:
        _abort(uid, incident, ticket, cause=type(exc).__name__)
        raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("uuid")
    parser.add_argument("incident")
    parser.add_argument("ticket")
    args = parser.parse_args()

    def cancel(signum, frame):
        raise SystemExit(128 + signum)

    signal.signal(signal.SIGTERM, cancel)
    signal.signal(signal.SIGHUP, cancel)
    run(args.uuid, args.incident, args.ticket)
