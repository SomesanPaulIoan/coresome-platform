"""Trusted host-only thermal management. No network or Docker access is delegated to a tenant."""

from __future__ import annotations

import contextlib
import fcntl
import json
import logging
import os
from pathlib import Path
import re
import secrets
import socket
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor

from . import thermal_review as review
from .common import atomic_write_json, load_json
from .power_profiles import UUID, policy
from .thermal_policy import CEILING, STALE, STABLE_SECONDS, board_ceiling, decide, limits
from .thermal_recovery import CORE_STOP
from .thermal_sensors import query, set_limit

LOG = logging.getLogger("thermal")
ROOT = Path("/var/lib/coresome-thermal")
RUNTIME = Path("/run/coresome-thermal")
STATE = ROOT / "policy-state.json"
LATEST = RUNTIME / "snapshot.json"
SETTINGS = ROOT / "thresholds.json"
ENABLED = Path("/etc/coresome/thermal-enabled")
BOOT = Path("/proc/sys/kernel/random/boot_id")
CONFIG = Path("/etc/coresome-agent/config.json")


@contextlib.contextmanager
def lock():
    RUNTIME.mkdir(mode=0o700, parents=True, exist_ok=True)
    ROOT.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (RUNTIME / "control.lock").open("a") as out:
        fcntl.flock(out, fcntl.LOCK_EX)
        yield


def snapshot():
    data = load_json(LATEST, {})
    age = time.monotonic() - data.get("tick", -100)
    if not 0 <= age < STALE or data.get("boot") != BOOT.read_text().strip():
        return {}
    return data.get("boards", {})


def review_permissions(response):
    """Cache only the latest authenticated controller decision, never across boots."""
    path = RUNTIME / "review-permissions.json"
    grants = response.get("thermal_review_ids") or {}
    if not grants and not path.exists():
        return
    atomic_write_json(path, {
        "boot": BOOT.read_text().strip(), "tick": time.monotonic(),
        "server_time": response.get("server_time"), "grants": grants,
    })


def authorized(uuid, incident):
    try:
        data = load_json(RUNTIME / "review-permissions.json", {})
        return bool(
            incident and data.get("boot") == BOOT.read_text().strip()
            and 0 <= time.monotonic() - data["tick"] < STALE
            and -2 <= time.time() - data["server_time"] < STALE
            and data["grants"].get(uuid) == incident
        )
    except (OSError, KeyError, ValueError, TypeError, AttributeError):
        return False


def settings(payload):
    if not isinstance(payload, dict) or not all(UUID.fullmatch(k) for k in payload):
        raise ValueError("Invalid thermal settings")
    checked = {u: limits(v) for u, v in payload.items()}
    if not checked:
        return
    with lock():
        if load_json(SETTINGS, {}) != checked:
            atomic_write_json(SETTINGS, checked)


def attach(payload):
    """Attach the compact read-only projection to the existing signed heartbeat."""
    if not ENABLED.exists():
        return
    try:
        entries = snapshot()
        persistent = load_json(STATE, {}).get("boards", {})
    except (OSError, ValueError, TypeError):
        entries, persistent = {}, {}
    for gpu in payload["gpus"]:
        info = entries.get(gpu["uuid"])
        if not info:
            info = {
                "blocked": True,
                "status": "unavailable",
                "reason": "Host telemetry stale",
            }
        gpu["thermal"] = info
    for metric in payload.get("instances", []):
        for rec in persistent.values():
            if (
                rec.get("stopped_allocation")
                and rec["stopped_allocation"] == metric.get("allocation_id")
                and rec.get("stopped_instance") == metric.get("instance_id")
                and not metric["running"]
            ):
                metric["thermal_stop_at"] = rec["stopped_at"]


def allowed(uuid, *, new=False):
    if not ENABLED.exists():
        return True
    try:
        b = snapshot().get(uuid)
    except (OSError, ValueError, TypeError):
        return False
    return bool(
        b and not b["isolate"] and b["status"] != "unavailable" and not (new and b["blocked"])
    )


def workload_limit(cfg, uuid, model, pair, role):
    """Keep the original boot and non-controller profiles at their safe values."""
    base = min(pair.get(role, min(pair.values())), CEILING)
    if role == "idle":
        return min(base, cfg.get("idle_power_limit_w_by_uuid", {}).get(uuid, base))
    if base != CEILING:
        return base
    # A release alone cannot activate a trial. The local operator must also
    # opt in this exact board and role. A mismatched or revoked stage falls
    # back to the original limit, without rewriting the miner table.
    options = cfg.get("thermal_stage_w_by_uuid")
    entry = options.get(uuid) if isinstance(options, dict) else None
    stage = entry.get(role) if isinstance(entry, dict) else None
    if type(stage) is int and stage in (340, 360):
        if stage <= board_ceiling(cfg.get("host_id"), uuid, model, role):
            return stage
    return base


def transition(profiles, devices, role, verify_only):
    """Lifecycle may lower a cap. Only a fresh feedback decision may raise it."""
    with lock():
        observed = snapshot()
        if role == "mining" and all(not observed.get(u) or observed[u]["isolate"] for u in devices):
            return
        rows = query()
        for u in devices:
            info = observed.get(u)
            if role == "ai" and (
                not info
                or info["isolate"]
                or info["status"] == "unavailable"
                or info["blocked"]
                and not verify_only
            ):
                raise ValueError("GPU thermal hold")
            if role == "mining" and (not info or info["isolate"]):
                continue  # Release of a stopped workload must never depend on starting a degraded miner.
            r = rows[u]
            cap = min(info["cap"], int(r["maximum"]))
            context = {}
            if cap > CEILING:
                cfg = load_json(CONFIG, {})
                context = dict(host_id=cfg.get("host_id"), model=r.get("model"), role=role)
                cap = min(cap, workload_limit(cfg, u, r.get("model"), profiles[u], role))
            else:
                cap = min(cap, profiles[u][role])
            if r["requested"] > cap and not verify_only:
                set_limit(u, cap, **context)
                r = query()[u]
            if not r["minimum"] <= r["requested"] <= cap or not 0 < r["enforced"] <= cap:
                raise ValueError("Thermal cap mismatch")


def thermal_change(uuid, before, after):
    if not ENABLED.exists() or after is None:
        return False
    b = snapshot().get(uuid, {})
    if b.get("cap") != after:
        return False
    current = before
    for v in b.get("changes") or []:
        if v["from"] == current and 0 <= time.time() - v["at"] < 300:
            current = v["to"]
    return current == after


def _run(*cmd, timeout=3):
    return subprocess.check_output(cmd, text=True, timeout=timeout, stderr=subprocess.DEVNULL)


def ownership(cfg):
    local = json.loads(Path(cfg["state_file"]).read_bytes())
    claims = {uid: local["allocations"][a] for uid, a in local["gpu_claims"].items()}
    live = {}
    fmt = '{{.ID}}|{{.Label "coresome.gpu.uuid"}}|{{.Label "coresome.allocation.id"}}|{{.Label "coresome.instance.id"}}|{{.Label "coresome.gpu.uuids"}}|{{.Label "coresome.kind"}}|{{.Label "coresome.managed"}}'
    for line in _run("/usr/bin/docker", "ps", "--no-trunc", "--format", fmt).splitlines():
        ident, miner, allocation, instance, devices, kind, managed = line.split("|")
        if not re.fullmatch("[0-9a-f]{64}", ident):
            raise ValueError("Container identity unavailable")
        if UUID.fullmatch(miner):
            if miner in live:
                raise ValueError("Conflicting miner ownership")
            live[miner] = {"role": "mining", "container": ident}
        if kind == "instance" and managed == "true" and allocation and instance:
            for uid in devices.split(","):
                if uid in live or not UUID.fullmatch(uid):
                    raise ValueError("Invalid assignment")
                record = claims.get(uid, {})
                if (
                    record.get("allocation_id") != allocation
                    or record.get("instance_id") != instance
                ):
                    raise ValueError("Unverified workload ownership")
                live[uid] = dict(
                    role="ai", container=ident, allocation=allocation, instance=instance
                )
    for uid, record in claims.items():
        live.setdefault(
            uid,
            dict(
                role="ai" if record["desired_state"] != "STOPPED" else "idle",
                allocation=record["allocation_id"],
                instance=record["instance_id"],
            ),
        )
    return live


def stop(uuid, owner):
    if not UUID.fullmatch(uuid):
        raise ValueError("Invalid device")
    if owner.get("role") == "ai" and owner.get("container"):
        # Exact immutable ID from host-created allocation labels and the durable UUID claim.
        _run("/usr/bin/docker", "stop", "--time", "2", owner["container"], timeout=6)
        return True
    if owner.get("role") == "mining":
        _run(
            "/usr/bin/systemctl",
            "--no-block",
            "stop",
            "coresome-miner@" + uuid + ".service",
        )
        # Normal container shutdown may take tens of seconds under load.
        # Shorten grace only after rechecking the immutable ID and both labels.
        if owner.get("container"):
            stop_container(uuid, owner)
    return False


def abort_miner(uuid, owner):
    """Stop the one unit, shortening its normal grace only for a verified trial miner."""
    if not UUID.fullmatch(uuid):
        raise ValueError("Invalid trial device")
    stop(uuid, {"role": "mining"})
    stop_container(uuid, owner)


def stop_container(uuid, owner):
    ident = owner.get("container")
    if owner.get("role") != "mining" or not re.fullmatch("[a-f0-9]{64}", ident or ""):
        return
    # Match both the immutable container and its managed single-board identity.
    found = _run(
        "/usr/bin/docker", "ps", "--no-trunc", "--filter", "id=" + ident,
        "--filter", "label=coresome.managed=true",
        "--filter", "label=coresome.gpu.uuid=" + uuid, "--format", "{{.ID}}",
    ).strip()
    if found == ident:
        _run("/usr/bin/docker", "stop", "--time", "1", ident, timeout=4)


def sensors(previous, wall):
    try:
        rows = json.loads(_run(sys.executable, "-B", "-m", "coresome.thermal_sensors", timeout=4))
        start = int(previous.get("wall", wall - 10))
        data = subprocess.run(
            [
                "/usr/bin/journalctl",
                "-k",
                "--since",
                "@" + str(max(0, start - 1)),
                "--no-pager",
                "--grep",
                "NVRM: Xid",
                "-o",
                "json",
                "--output-fields=__REALTIME_TIMESTAMP,MESSAGE",
                "-n",
                "256",
            ],
            timeout=2,
            capture_output=True,
            text=True,
        ).stdout
        by_bus = {r["bus"].lower()[-12:-2]: r for r in rows.values()}
        for line in data.splitlines():
            item = json.loads(line)
            stamp = int(item["__REALTIME_TIMESTAMP"]) / 1e6
            match = re.search(
                r"NVRM: Xid \(PCI:([0-9a-f]{4}:[0-9a-f]{2}:[0-9a-f]{2})(?:\.\d)?\):\s*(\d+)",
                str(item.get("MESSAGE", "")),
                re.I,
            )
            if match and stamp > previous.get("wall", wall - 10):
                dev = by_bus.get(match[1].lower())
                if dev is not None:
                    dev["xid"] = int(match[2])
                    dev["xid_count"] = dev.get("xid_count", 0) + 1
        return rows
    except Exception as exc:
        LOG.error("Sensor collection failed (%s)", type(exc).__name__)
        return {}


def event(s, r, role, wall, kind, reason):
    e = dict(
        at=wall,
        kind=kind,
        reason=reason,
        role=role,
        core=r.get("core"),
        margin=r.get("margin"),
        draw=r.get("draw"),
        cap=s.get("cap"),
        memory=r.get("memory"),
        hotspot=r.get("hotspot"),
        minimum=r.get("minimum"),
        min_fan_rpm=r.get("min_fan_rpm"),
        trend=s.get("trend"),
        xid=r.get("xid"),
        fan=r.get("fan"),
        graphics_mhz=r.get("graphics_mhz"),
        memory_mhz=r.get("memory_mhz"),
        hw_us=r.get("hw_us"),
        sw_us=r.get("sw_us"),
        brake_us=r.get("brake_us"),
    )
    s["events"] = (s.get("events", []) + [e])[-12:]
    return e


def floor_warning(s, now, wall):
    """Leave a running, hot GPU under independent supervision and alert early."""
    if (s["isolate"] or now - s.get("floor_since", now) < 120
            or wall - s.get("floor_alert", 0) < 900):
        return False
    s["floor_alert"] = wall
    return True


def tick(*, boot=False, watchdog=False):
    cfg = json.loads(CONFIG.read_bytes())
    profiles = policy(cfg)
    boot_id = BOOT.read_text().strip()
    with lock():
        if watchdog and snapshot():
            return
        now, wall = time.monotonic(), time.time()
        previous = load_json(RUNTIME / "state.json", None) or load_json(STATE, {})
        changed_boot = previous.get("boot") != boot_id
        existing = {} if changed_boot else load_json(LATEST, {}).get("boards", {})
        configured = load_json(SETTINGS, {})
        owners = {} if boot else ownership(cfg)
        rows = sensors(previous, wall)
        if boot:
            for _ in range(10):
                if profiles.keys() <= rows.keys():
                    break
                time.sleep(2)
                rows = sensors(previous, wall)
            if not rows:
                raise RuntimeError("Driver telemetry unavailable at boot")
        if boot:
            for uid in profiles.keys() & rows.keys():
                _run("/usr/bin/nvidia-smi", "-i", uid, "-pm", "1")
        states, view, critical, actions = {}, {}, {}, {}
        # An unknown GPU is fenced until it has an operator-approved baseline.
        for u in set(rows) - profiles.keys():
            view[u] = dict(
                blocked=True,
                isolate=True,
                status="unavailable",
                sample_at=wall,
                reason="Missing approved profile",
                **rows[u],
            )
        for u, pair in profiles.items():
            prior = previous.get("boards", {}).get(u, {})
            owner = owners.get(u, {"role": "idle"})
            role = owner["role"]
            r = rows.get(
                u,
                {
                    "absent": bool(rows),
                    "failure": "GPU absent" if rows else "Sensor collection failed",
                },
            )
            baseline = workload_limit(cfg, u, r.get("model"), pair, role)
            config = limits(configured.get(u, {}))
            # A different workload needs its own cool period before adding watts.
            # Keep the cap, urgent timers, and any inspection latch intact.
            if prior.get("role") != role or prior.get("baseline") != baseline:
                prior = dict(prior)
                prior.pop("cool", None)
            s = decide(
                prior,
                r,
                baseline,
                now,
                config,
                reset=changed_boot,
                host_id=cfg.get("host_id"),
                uuid=u,
                role=role,
            )
            s["role"] = role
            if changed_boot and prior.get("inspection"):
                s.update(inspection=True, isolate=True, blocked=True)
            if s["status"] == "unavailable" and prior.get("inspection"):
                s["isolate"] = True
            if (r.get("enforced") or 0) > s["cap"] and r.get("requested") == s["cap"]:
                s.update(
                    status="unavailable",
                    reason="Driver did not enforce cap",
                    blocked=True,
                    isolate=True,
                    inspection=True,
                )
            # A first trip can be classified only from measurements taken at
            # the event. A pre-existing physical hold has no new review path.
            if changed_boot or not 0 < now - prior.get("at", -100) <= review.MAX_GAP:
                s.pop("coverage_since", None)
            if review.sound(r, config):
                s.setdefault("coverage_since", now)
            else:
                s.pop("coverage_since", None)
            if not changed_boot and review.isolated(prior, s, r, config, now):
                s["review_id"] = secrets.token_hex(16)
            states[u] = s
            if (
                r.get("requested") is not None
                and r.get("minimum") is not None
                and r.get("maximum") is not None
            ):
                if (
                    r["requested"] != s["cap"]
                    and r["minimum"] <= s["cap"] <= min(r["maximum"], baseline)
                    and (s["cap"] < r["requested"] or s["status"] == "recovering" and not boot)
                ):
                    actions[u] = s["cap"]

        def write(item):
            try:
                u, watts = item
                if watts > CEILING:
                    set_limit(
                        u,
                        watts,
                        host_id=cfg.get("host_id"),
                        model=rows[u].get("model"),
                        role=states[u]["role"],
                    )
                else:
                    set_limit(u, watts)
                return True
            except Exception:
                return False

        if actions:
            with ThreadPoolExecutor(max_workers=8) as pool:
                ok = dict(zip(actions, pool.map(write, actions.items())))
            try:
                checked = query()
            except Exception:
                checked = {}
        for u, s in states.items():
            prior = previous.get("boards", {}).get(u, {})
            r = rows.get(u, {})
            owner = owners.get(u, {"role": "idle"})
            before = r.get("requested")
            enforced_before = r.get("enforced")
            if u in actions:
                chk = checked.get(u, {})
                if (
                    not ok[u]
                    or chk.get("requested") != s["cap"]
                    or not 0 < (chk.get("enforced") or 0) <= s["cap"]
                ):
                    s.update(
                        status="unavailable",
                        reason="Power write failed verification",
                        blocked=True,
                        isolate=True,
                        inspection=True,
                    )
                else:
                    s["changes"] = (
                        s.get("changes", []) + [{"from": before, "to": s["cap"], "at": wall}]
                    )[-8:]
                    r.update(requested=chk["requested"], enforced=chk["enforced"])
            supervised = False
            if prior.get("review_id"):
                supervised = review.guard(
                    s, r, limits(configured.get(u, {})), now,
                    reset=changed_boot or u in actions, previous=prior,
                    authorized=authorized(u, s["review_id"]) if s.get("trial") else False,
                )
            elif s.get("review_id") and (s["status"] != "critical" or
                                         r.get("enforced") != r.get("minimum")):
                review.fail(s, "Power verification failed. Physical inspection required")
            if s["isolate"] and not boot and not supervised:
                critical[u] = owner
            role = owner["role"]
            invalidated = prior.get("review_id") and not s.get("review_id")
            changing = bool(invalidated or s["status"] != prior.get("status", "healthy"))
            reason = s["reason"]
            kind = "review_aborted" if invalidated else s["status"]
            increased = any(
                (r.get(k) or 0) > prior.get(k, r.get(k) or 0)
                for k in ("hw_us", "sw_us", "brake_us")
            )
            for k in ("hw_us", "sw_us", "brake_us"):
                if r.get(k) is not None:
                    s[k] = r[k]
            if increased and wall - prior.get("counter_alert", 0) >= 300:
                s["counter_alert"] = wall
                if not changing:
                    kind, reason = (
                        "slowdown",
                        "Thermal or electrical slowdown counter increased",
                    )
                changing = True
            if (
                s["status"] == "urgent"
                and now - s.get("danger_since", now) >= 45
                and wall - s.get("hot_alert", 0) > 300
            ):
                s["hot_alert"] = wall
                changing, kind, reason = True, "persistent", "Still hot after reduction"
            if s["blocked"]:
                s.setdefault("blocked_at", wall)
                if (not s["isolate"] and wall - s["blocked_at"] > 900
                        and wall - s.get("review_alert", 0) > 3600):
                    s["review_alert"] = wall
                    changing, kind, reason = (
                        True,
                        "maintenance",
                        "Unable to recover, inspect cooling",
                    )
            else:
                s.pop("blocked_at", None)
            if not s["isolate"] and s.get("maintenance") and not prior.get("maintenance"):
                event(
                    s,
                    r,
                    role,
                    wall,
                    "maintenance",
                    "Repeated thermal events, check cooling",
                )
            if not s["blocked"] and prior.get("blocked"):
                changing, kind, reason = (
                    True,
                    "readmitted",
                    "Thermal admission restored",
                )
            if not prior and s["status"] == "protecting" and s["reason"] == "Holding reduced power":
                reason = "Retained lower board limit"
            if not changing and u not in actions and floor_warning(s, now, wall):
                changing, kind, reason = True, "persistent", "Above target at minimum power, inspect airflow"
            if changing or u in actions:
                e = event(s, r, role, wall, kind, reason or "Thermal status changed")
                e.update(requested_before=before, enforced_before=enforced_before,
                         requested_after=r.get("requested"), enforced_after=r.get("enforced"))
                if invalidated:
                    e.update(review_id=prior["review_id"], ticket=(prior.get("trial") or {}).get("ticket"))
                elif s.get("review_id"):
                    e["review_id"] = s["review_id"]
                LOG.log(
                    logging.WARNING if changing else logging.INFO,
                    "GPU %s %s",
                    u,
                    json.dumps(e),
                )
            history = existing.get(u, {}).get("history", [])
            if not history or wall - history[-1][0] >= 29:
                history = (
                    history
                    + [
                        [
                            int(wall),
                            r.get("core"),
                            r.get("draw"),
                            r.get("requested"),
                            r.get("margin"),
                        ]
                    ]
                )[-60:]
            data = {
                k: s.get(k)
                for k in (
                    "cap",
                    "status",
                    "blocked",
                    "isolate",
                    "baseline",
                    "reason",
                    "trend",
                    "events",
                    "changes",
                )
            }
            data.update(
                r,
                history=history,
                sample_at=wall,
                role=role,
                limits=limits(configured.get(u, {})),
                core_stop=min(CORE_STOP, limits(configured.get(u, {}))["critical"],
                              r.get("core_max") or CORE_STOP, r.get("slowdown_max") or CORE_STOP),
                cool_seconds=round(max(0, now - s.get("cool", now))),
                cooling_advisory=bool(s.get("maintenance")),
                admission_seconds=round(
                    min(STABLE_SECONDS, max(0, now - s.get("admission_since", now)))
                ),
                episodes=len(s.get("episodes", [])),
            )
            if s.get("review_id"):
                data.update(review_id=s["review_id"], supervising=supervised)
            view[u] = data
        current = dict(wall=wall, tick=now, boot=boot_id, boards=states)
        # Fence admission before stopping an affected unit. Never release an allocation here.
        atomic_write_json(LATEST, dict(boot=boot_id, tick=now, boards=view))
        if critical:
            for uid, owner in critical.items():
                try:
                    old = previous.get("boards", {}).get(uid, {})
                    if old.get("trial") and owner.get("role") == "mining":
                        abort_miner(uid, owner)
                    elif stop(uid, owner):
                        states[uid].update(
                            stopped_allocation=owner["allocation"],
                            stopped_instance=owner["instance"],
                            stopped_at=time.time(),
                        )
                except Exception:
                    LOG.critical("Isolation requires retry on %s", uid)
        if (
            changed_boot
            or actions
            or any(
                any(
                    s.get(k) != previous.get("boards", {}).get(u, {}).get(k)
                    for k in (
                        "status",
                        "events",
                        "inspection",
                        "maintenance",
                        "urgent_latch",
                        "stopped_at",
                        "review_id",
                    )
                )
                for u, s in states.items()
            )
            or wall - previous.get("checkpoint", 0) >= 60
        ):
            current["checkpoint"] = wall
            atomic_write_json(STATE, current)
        else:
            current["checkpoint"] = previous["checkpoint"]
        atomic_write_json(RUNTIME / "state.json", current)
        if not boot and not watchdog:
            for uid, state in states.items():
                if state.get("resume_miner") and not state["isolate"] and not state.get("inspection"):
                    try:
                        resume_miner(cfg, uid)
                    except Exception:
                        LOG.error("Automatic miner recovery refused for %s", uid)


def resume_miner(cfg, uid):
    """Only resume a miner stopped by this controller, through normal admission."""
    if not UUID.fullmatch(uid) or not ENABLED.exists():
        return
    unit = "coresome-miner@" + uid + ".service"
    def prop(name):
        return _run("/usr/bin/systemctl", "show", unit, "--property=" + name, "--value").strip()

    if (prop("UnitFileState") != "enabled" or prop("ActiveState") != "inactive"
            or "allow-miner" not in prop("ExecCondition") or uid in ownership(cfg)
            or not allowed(uid)):
        return
    _run("/usr/bin/systemctl", "--no-block", "start", unit)


def fallback():
    """Driver or controller failure. Lower only, retain claims and stop only verified workloads."""
    cfg = json.loads(CONFIG.read_bytes())
    profiles = policy(cfg)
    try:
        rows = query(
            {
                "uuid": "uuid",
                "requested": "power.limit",
                "minimum": "power.min_limit",
                "maximum": "power.max_limit",
            }
        )
    except Exception:
        rows = {}
    for u, r in rows.items():
        try:
            if u in profiles and 0 < r["minimum"] < r["requested"]:
                set_limit(u, int(r["minimum"]))
        except Exception:
            LOG.critical("Cannot verify fail-safe cap for %s", u)
    try:
        owners = ownership(cfg)
    except Exception:
        owners = {u: {"role": "mining"} for u in profiles}
    for u, owner in owners.items():
        try:
            stop(u, owner)
        except Exception:
            LOG.critical("Unable to verify emergency stop on %s", u)


def main():
    if os.geteuid() != 0 or not ENABLED.exists():
        raise SystemExit(1)
    args = sys.argv[1:]
    if args[:1] == ["allow-miner"] and len(args) == 2:
        if UUID.fullmatch(args[1]):
            if allowed(args[1]):
                return
            from .thermal_supervisor import consume_start
            if consume_start(args[1]):
                return
        raise SystemExit(1)
    if args[:1] == ["inspected"] and len(args) == 3 and UUID.fullmatch(args[1]):
        # A local operator can only acknowledge a physically inspected, cool, unloaded board.
        u = args[1]
        if not re.fullmatch(r"[a-zA-Z0-9._-]{5,64}", args[2]):
            raise SystemExit("Supply an inspection ticket reference")
        with lock():
            b = snapshot().get(u, {})
            if (
                b.get("cool_seconds", 0) < 300
                or b.get("role") != "idle"
                or u in ownership(json.loads(CONFIG.read_bytes()))
            ):
                raise SystemExit("Require a fresh, unclaimed board and five cool minutes")
            data = load_json(RUNTIME / "state.json", {})
            row = data["boards"][u]
            if not (row.get("inspection") or row.get("maintenance")):
                raise SystemExit("No inspection pending")
            if row.get("trial"):
                raise SystemExit("Cannot acknowledge inspection during supervision")
            row.pop("review_id", None)
            row.pop("remote_passed_at", None)
            row.update(inspection=False, maintenance=False, episodes=[], urgent_latch=False)
            row.pop("cool", None)
            event(row, b, "idle", time.time(), "inspected", "Inspection " + args[2])
            atomic_write_json(STATE, data)
            atomic_write_json(RUNTIME / "state.json", data)
            LOG.warning("Physical inspection acknowledged for %s under %s", u, args[2])
        return
    if args == ["boot"]:
        tick(boot=True)
        if not snapshot() or any(b.get("status") == "unavailable" for b in snapshot().values()):
            raise SystemExit("Boot power verification incomplete")
        return
    if args == ["guard"]:
        try:
            if not snapshot():
                tick(watchdog=True)
        except Exception:
            fallback()
            raise
        return
    if args != ["run"]:
        raise SystemExit(2)
    # systemd tools (notably journalctl) issue their own READY and STOPPING signals.
    # Keep the watchdog socket exclusively in this long-lived parent process.
    notify = os.environ.pop("NOTIFY_SOCKET", None)
    due = time.monotonic()
    ready = False
    while True:
        try:
            tick()
            ready = True
        except Exception as exc:
            LOG.critical("Thermal loop error %s", type(exc).__name__)
            try:
                fresh = bool(snapshot())
            except Exception:
                fresh = False
            if not fresh:
                fallback()
        if ready and notify:
            address = notify
            with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as sock:
                sock.sendto(
                    b"READY=1\nWATCHDOG=1",
                    ("\0" + address[1:]) if address.startswith("@") else address,
                )
        due += 5
        if due < time.monotonic():
            due = time.monotonic()
        time.sleep(max(0, due - time.monotonic()))


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    main()
