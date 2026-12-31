"""Pure per-UUID feedback law. Time is monotonic within a boot, wall time is for receipts."""

from __future__ import annotations

import hashlib
import math

from .thermal_recovery import CORE_STOP, driver_incident, protect

DEFAULTS = {
    "recover": 72,
    "target": 75,
    "urgent": 80,
    "critical": 83,
    "margin": 3,
    "memory": 95,
    "hotspot": 95,
}
STALE = 15
CEILING = 320
STABLE_SECONDS = 300

# Release-controlled, keyed by (full SHA-256 of GPU UUID, workload). Each
# entry is an ordered list of authorized stages, including the 320 W base.
# No raised stages are authorized for the installed wiring yet. Neither a
# heartbeat nor the threshold API can supply or extend this inventory.
RIG2_4090_STAGES: dict[tuple[str, str], tuple[int, ...]] = {}


def board_ceiling(host_id, uuid, model, role):
    if (
        host_id != "rig2"
        or model != "NVIDIA GeForce RTX 4090"
        or role not in ("mining", "ai")
        or not isinstance(uuid, str)
        or not uuid.startswith("GPU-")
    ):
        return CEILING
    key = hashlib.sha256(uuid.encode()).hexdigest(), role
    stages = RIG2_4090_STAGES.get(key)
    if stages == (320, 340):
        return 340
    if stages == (320, 340, 360):
        return 360
    return CEILING


def limits(*policies):
    """Only tighter limits are accepted. Host and device policies intersect."""
    cfg = DEFAULTS.copy()
    for policy in policies:
        if not isinstance(policy, dict) or set(policy) - set(cfg):
            raise ValueError("Unexpected thermal setting")
        for key, value in policy.items():
            if type(value) is not int:
                raise ValueError("Use whole degrees")
            if key == "margin":
                if not DEFAULTS[key] <= value <= 12:
                    raise ValueError("Invalid thermal margin")
                cfg[key] = max(cfg[key], value)
            else:
                if not 45 <= value <= DEFAULTS[key]:
                    raise ValueError("Unsafe thermal setting")
                cfg[key] = min(cfg[key], value)
    if not (cfg["recover"] + 2 <= cfg["target"] < cfg["urgent"] < cfg["critical"]):
        raise ValueError("Inconsistent thermal thresholds")
    return cfg


def number(v):
    return type(v) in (float, int) and math.isfinite(v)


def eligible(row, now):
    return bool(
        isinstance(row, dict)
        and row.get("blocked") is False
        and number(row.get("sample_at"))
        and -2 <= now - row["sample_at"] <= STALE
    )


def decide(
    old, sensor, baseline, now, cfg=None, *, reset=False, host_id=None, uuid=None, role=None
):
    """Return a new state. A recovery step must never compound a reduced baseline."""
    cfg = limits(cfg or {})
    ceiling = board_ceiling(host_id, uuid, sensor.get("model"), role)
    s = dict(old)
    core = sensor.get("core")
    low, high, current = (sensor.get(k) for k in ("minimum", "maximum", "requested"))
    ok = all(number(v) and v > 0 for v in (low, high, current, sensor.get("enforced"), baseline))
    if ok:
        low = math.ceil(low)
        high = math.floor(min(high, baseline, ceiling))
        ok = low <= min(high, CEILING) and low <= current <= sensor["maximum"]
    cap = min(high, math.floor(current), int(s.get("cap", high))) if ok else None
    if ok:
        cap = max(low, cap)
    gap = reset or not 0 < now - s.get("at", -100) <= 12
    # Never bootstrap a new stage from a high driver default or stale state.
    # Recovery above the fleet default has to earn a fresh cool window.
    if (
        ok
        and high > CEILING
        and (
            gap
            or not number(sensor.get("margin"))
            or any(type(sensor.get(k)) is not bool for k in ("hw", "sw", "brake"))
            or s.get("maintenance")
        )
    ):
        high = CEILING
        cap = min(cap, CEILING)
    if reset:
        s.pop("last_core_stop", None)
        s.pop("episodes", None)
        s.pop("lost_since", None)
    if gap:
        for key in (
            "fan_stopped_since",
            "cool",
            "hw_since",
            "slow_since",
            "trend",
            "danger_since",
            "floor_since",
            "rising_since",
            "early_cut",
            "admission_since",
        ):
            s.pop(key, None)
        s["last_change"] = now if old else now - 60
    prev = s.get("status", "healthy")
    for key in ("core", "memory", "hotspot", "margin", "sw", "hw", "brake", "min_fan_rpm", "fan"):
        if key in ("sw", "hw", "brake"):
            if isinstance(sensor.get(key), bool):
                s["has_" + key] = True
            continue
        if number(sensor.get(key)):
            s["has_" + key] = True
    lost = any(
        s.get("has_" + k) and not number(sensor.get(k)) for k in ("memory", "hotspot", "margin", "min_fan_rpm", "fan")
    ) or any(
        s.get("has_" + k) and not isinstance(sensor.get(k), bool) for k in ("sw", "hw", "brake")
    )
    valid = (
        ok
        and all(
            sensor.get(k) is None or (number(sensor[k]) and 0 < sensor[k] < 150)
            for k in ("memory", "hotspot")
        )
        and number(core)
        and 0 < core < 150
        and not lost
        and not sensor.get("failure")
    )
    s.update(at=now, baseline=baseline, reason="", isolate=False)
    if valid:
        s.pop("lost_since", None)
        s.pop("lost_count", None)
    if not valid:
        for key in ("floor_since", "rising_since", "early_cut"):
            s.pop(key, None)
        s.pop("resume_miner", None)
        s.setdefault("lost_since", now)
        s["lost_count"] = s.get("lost_count", 0) + 1
        s.pop("cool", None)
        s.pop("admission_since", None)
        if ok:
            cap = low
        s.update(
            status="unavailable",
            reason=sensor.get("failure") or "Monitoring unavailable",
            blocked=True,
            isolate=not ok
            and sensor.get("absent", False)
            or s["lost_count"] >= 3
            or now - s["lost_since"] >= 10,
        )
        if (s["isolate"] or s.get("inspection") or s.get("cooldown")
                or sensor.get("xid") or (number(core) and core >= CORE_STOP)):
            s.update(inspection=True, isolate=True)
            s.pop("cooldown", None)
        s["cap"] = cap if ok else old.get("cap", min(baseline, CEILING))
        return s

    memory, hotspot = sensor.get("memory"), sensor.get("hotspot")
    margin = sensor.get("margin")

    def threshold(name, default):
        v = sensor.get(name)
        return min(default, v) if number(v) and v > 0 else default

    critical = threshold("slowdown_max", threshold("core_max", cfg["critical"]))
    mem_max = threshold("memory_max", cfg["memory"])
    danger = min(cfg["urgent"], critical - 2, CORE_STOP - 2)
    target = min(cfg["target"], danger - 3)
    cool = min(cfg["recover"], target - 2)
    margins = [critical - core]
    if number(memory):
        margins.append(mem_max - memory)
    if number(hotspot):
        margins.append(cfg["hotspot"] - hotspot)

    # A sampled level can miss an event between ticks. Use fresh counter
    # increments to interrupt recovery, never a lifetime nonzero total.
    def advanced(key):
        return number(sensor.get(key)) and number(old.get(key)) and sensor[key] > old[key]

    brake = sensor.get("brake") or advanced("brake_us")
    hw = bool(sensor.get("hw"))
    slow = hw or bool(sensor.get("sw"))
    recent_slowdown = advanced("hw_us") or advanced("sw_us")
    fast = (
        core > danger
        or min(margins) <= 2
        or slow
        or brake
        or (number(margin) and margin <= cfg["margin"])
    )
    warn = core > target or min(margins) < 6
    safe = (
        core < cool
        and min(margins) >= 7
        and (margin is None or margin >= cfg["margin"] + 3)
        and not fast
        and not warn
        and not recent_slowdown
    )
    for name, active in (
        ("slow_since", slow),
        ("hw_since", hw),
        ("danger_since", fast),
        ("cool", safe),
    ):
        if active:
            s.setdefault(name, now)
        else:
            s.pop(name, None)
    trend = (
        0
        if gap or not number(s.get("previous"))
        else (0.65 * s.get("trend", 0) + 0.35 * (core - s["previous"]) * 30 / (now - old["at"]))
    )
    s.update(previous=core, trend=round(trend, 3))
    # Two consecutive observations near the top of the operating band.
    # A single large change after idle must not become a recurring derate.
    loaded = role in ("mining", "ai")
    if loaded and target - 1 <= core <= target and trend >= 2 and not warn and not fast:
        s.setdefault("rising_since", now)
    else:
        s.pop("rising_since", None)
    # Only time actually measured at the driver floor counts. Oscillation
    # between warning and urgent must not reset the cooling advisory.
    if loaded and core > target and current == sensor["enforced"] == low:
        s.setdefault("floor_since", now)
    else:
        s.pop("floor_since", None)
    hot = (
        min(margins) <= 0
        or now - s.get("hw_since", now) >= 15
        or now - s.get("slow_since", now) >= 60
    )
    s["episodes"] = [t for t in s.get("episodes", []) if 0 <= now - t < 3600][-3:]
    if fast and not s.get("urgent_latch"):
        s["episodes"] = s["episodes"][-2:] + [now]
        if len(s["episodes"]) >= 3:
            s["maintenance"] = True
    if fast or (prev == "inspection" and s.get("maintenance")):
        s["urgent_latch"] = True
    # A cooling recommendation and a safety interlock have distinct lifetimes.
    # In particular, requalify old maintenance holds on *new* observations.
    # Admission can resume at the target, even while power recovery is unsafe.
    s.pop("steady_since", None)
    stable = (
        not fast
        and not warn
        and not recent_slowdown
        and (margin is None or margin >= cfg["margin"] + 3)
    )
    if stable:
        s.setdefault("admission_since", now)
    else:
        s.pop("admission_since", None)
    steady = now - s.get("admission_since", now)
    if steady >= STABLE_SECONDS:
        s["urgent_latch"] = False
    if steady >= 3600:
        s["maintenance"] = False
    # A missing fan response at operating temperature is independent of
    # a recoverable core-only trip. Allow for normal zero-RPM startup.
    stalled = False
    no_fan = sensor.get("fan") == 0 or sensor.get("min_fan_rpm") == 0
    if role in ("ai", "mining") and core >= 65 and no_fan:
        s.setdefault("fan_stopped_since", now)
        if now - s["fan_stopped_since"] >= 15:
            stalled = hot = True
    else:
        s.pop("fan_stopped_since", None)
    if sensor.get("xid"):
        s["last_xid"] = sensor["xid"]
    if hot or sensor.get("xid") or s.get("inspection"):
        s.update(
            inspection=True,
            status="critical" if hot else "inspection",
            reason=(
                driver_incident(old, sensor)
                if sensor.get("xid")
                else "Missing fan response"
                if stalled
                else "Critical sensor or persistent slowdown"
                if hot
                else "Physical inspection required"
            ),
            isolate=True,
        )
        cap = low
    elif fast:
        s.update(
            status="urgent",
            reason="Electrical brake"
            if brake
            else "Thermal slowdown"
            if slow
            else "Low thermal margin"
            if core <= danger
            else "Above urgent threshold",
        )
        if (prev != "urgent" and not old.get("urgent_latch")) or now - s["last_change"] >= 15:
            cap = max(low, cap - (30 if trend >= 2 or hw or brake else 20))
        if (now - s["danger_since"] >= 120 and cap == low
                and (brake or slow or min(margins) <= 2
                     or (number(margin) and margin <= cfg["margin"]))):
            s.update(
                status="critical",
                reason="No relief at minimum power",
                inspection=True,
                isolate=True,
            )
    elif warn:
        s.update(status="protecting", reason="Above target")
        wait = 30 if trend >= 1 else 60 if trend < -0.5 else 45
        if s.get("early_cut") and trend >= 1:
            wait = 15
        if now - s["last_change"] >= wait:
            cap = max(low, cap - (15 if trend >= 2 and prev == "protecting" else 10))
    elif (cap > low and now - s.get("rising_since", now) >= 5
          and now - s["last_change"] >= 30 and core >= old.get("previous", core)):
        cap = max(low, cap - 5)
        s.update(status="protecting", reason="Rapid rise near target", early_cut=True)
    elif cap < high or s.get("urgent_latch"):
        s.update(status="protecting", reason="Holding reduced power")
        cautious = s.get("maintenance", False)
        if (
            safe
            and trend < 1
            and now - s["cool"] >= STABLE_SECONDS
            and not s.get("urgent_latch")
            and now - s["last_change"] >= (300 if cautious else 60)
            and (
                not cautious or (steady >= 900 and (margin is None or margin >= cfg["margin"] + 6))
            )
        ):
            cap = min(high, cap + min(5 if cautious else 10, max(1, int(high * 0.05))))
            s.update(status="recovering", reason="Sustained cooling")
        elif safe and prev == "recovering":
            s.update(status="recovering", reason="Stabilizing")
    else:
        s.update(status="healthy")
    if s.get("urgent_latch") and not fast and not s["isolate"]:
        s.update(status="protecting", reason="Verifying sustained thermal recovery")
    if cap != old.get("cap", current) or current != cap:
        s["last_change"] = now
        if s["reason"] != "Rapid rise near target":
            s.pop("early_cut", None)
    s.update(cap=cap, blocked=bool(s.get("inspection") or s.get("urgent_latch")))
    protect(old, s, sensor, now, role, safe=safe,
            fault=brake or slow or recent_slowdown or min(margins[1:], default=7) < 6
            or (core >= CORE_STOP and no_fan)
            or (number(margin) and margin <= cfg["margin"]),
            minimum=low, reset=reset)
    return s


def admitted(topology, now):
    # Pre-rollout agents have no thermal key. Enrollment is sticky after first observation.
    return "thermal" not in topology or eligible(topology["thermal"], now)


def topology_only(topology):
    return {k: v for k, v in topology.items() if k != "thermal"}


def projection(record, now, *, host_id=None, uuid=None, model=None):
    if not isinstance(record, dict) or not record:
        return {
            "blocked": True,
            "status": "unavailable",
            "reason": "Missing thermal heartbeat",
        }
    live = number(record.get("sample_at")) and -2 <= now - record["sample_at"] <= STALE
    if not live:
        return dict(record, status="unavailable", blocked=True, reason="Thermal telemetry stale")
    if (
        record.get("status") not in {"healthy", "recovering", "protecting"}
        or record.get("isolate") is not False
        or not number(record.get("core"))
        or record["core"] >= CORE_STOP
        or not all(
            number(record.get(k))
            for k in ("cap", "enforced", "requested", "baseline", "minimum", "maximum")
        )
        or not 0
        < record["minimum"]
        <= record["requested"]
        <= record["cap"]
        <= min(
            record["maximum"],
            record["baseline"],
            board_ceiling(host_id, uuid, model, record.get("role")),
        )
        or not 0 < record["enforced"] <= record["cap"]
    ):
        return dict(record, blocked=True)
    return record
