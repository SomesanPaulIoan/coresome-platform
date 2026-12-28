"""Pure per-UUID feedback law. Time is monotonic within a boot, wall time is for receipts."""

from __future__ import annotations

import math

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


def decide(old, sensor, baseline, now, cfg=None, *, reset=False):
    """Return a new state. A recovery step must never compound a reduced baseline."""
    cfg = limits(cfg or {})
    s = dict(old)
    core = sensor.get("core")
    low, high, current = (sensor.get(k) for k in ("minimum", "maximum", "requested"))
    ok = all(number(v) and v > 0 for v in (low, high, current, sensor.get("enforced"), baseline))
    if ok:
        low = math.ceil(low)
        high = math.floor(min(high, baseline, CEILING))
        ok = low <= high and low <= current <= sensor["maximum"]
    cap = min(high, math.floor(current), int(s.get("cap", high))) if ok else None
    if ok:
        cap = max(low, cap)
    gap = reset or not 0 < now - s.get("at", -100) <= 12
    if reset:
        s.pop("episodes", None)
        s.pop("lost_since", None)
    if gap:
        for key in ("cool", "hw_since", "slow_since", "trend", "danger_since", "steady_since"):
            s.pop(key, None)
        s["last_change"] = now if old else now - 60
    prev = s.get("status", "healthy")
    for key in ("core", "memory", "hotspot", "margin"):
        if number(sensor.get(key)):
            s["has_" + key] = True
    lost = any(
        s.get("has_" + k) and not number(sensor.get(k)) for k in ("memory", "hotspot", "margin")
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
        s.setdefault("lost_since", now)
        s["lost_count"] = s.get("lost_count", 0) + 1
        s.pop("cool", None)
        s.pop("steady_since", None)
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
        if s["isolate"]:
            s["inspection"] = True
        s["cap"] = cap if ok else old.get("cap", min(baseline, CEILING))
        return s

    memory, hotspot = sensor.get("memory"), sensor.get("hotspot")
    margin = sensor.get("margin")

    def threshold(name, default):
        v = sensor.get(name)
        return min(default, v) if number(v) and v > 0 else default

    critical = threshold("slowdown_max", threshold("core_max", cfg["critical"]))
    mem_max = threshold("memory_max", cfg["memory"])
    danger = min(cfg["urgent"], critical - 2)
    target = min(cfg["target"], danger - 3)
    cool = min(cfg["recover"], target - 2)
    margins = [critical - core]
    if number(memory):
        margins.append(mem_max - memory)
    if number(hotspot):
        margins.append(cfg["hotspot"] - hotspot)
    hw = bool(sensor.get("hw"))
    slow = hw or bool(sensor.get("sw"))
    fast = (
        core > danger
        or min(margins) <= 2
        or slow
        or sensor.get("brake")
        or (number(margin) and margin <= cfg["margin"])
    )
    warn = core > target or min(margins) < 6
    safe = (
        core < cool
        and min(margins) >= 7
        and (margin is None or margin >= cfg["margin"] + 3)
        and not fast
        and not warn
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
    hot = (
        min(margins) <= 0
        or now - s.get("hw_since", now) >= 15
        or now - s.get("slow_since", now) >= 60
    )
    if fast and not s.get("urgent_latch"):
        s["episodes"] = [t for t in s.get("episodes", []) if 0 <= now - t < 3600][-2:] + [now]
        if len(s["episodes"]) >= 3:
            s["maintenance"] = True
    if fast:
        s["urgent_latch"] = True
    if not fast and not warn and (margin is None or margin > cfg["margin"] + 1):
        s.setdefault("steady_since", now)
    else:
        s.pop("steady_since", None)
    if now - s.get("steady_since", now) >= 300 and not s.get("maintenance"):
        s["urgent_latch"] = False
    if hot or sensor.get("xid") or s.get("inspection"):
        s.update(
            inspection=True,
            status="critical" if hot else "inspection",
            reason=(
                "Driver Xid"
                if sensor.get("xid")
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
            if sensor.get("brake")
            else "Thermal slowdown"
            if slow
            else "Low thermal margin"
            if core <= danger
            else "Above urgent threshold",
        )
        if (prev != "urgent" and not old.get("urgent_latch")) or now - s["last_change"] >= 15:
            cap = max(low, cap - (30 if trend >= 2 or hw or sensor.get("brake") else 20))
        if now - s["danger_since"] >= 120 and cap == low:
            s.update(
                status="critical",
                reason="No relief at minimum power",
                inspection=True,
                isolate=True,
            )
    elif warn:
        s.update(status="protecting", reason="Above target")
        wait = 30 if trend >= 1 else 60 if trend < -0.5 else 45
        if now - s["last_change"] >= wait:
            cap = max(low, cap - (15 if trend >= 2 and prev == "protecting" else 10))
    elif cap < high or s.get("urgent_latch"):
        s.update(status="protecting", reason="Holding reduced power")
        if (
            safe
            and now - s["cool"] >= 300
            and now - s["last_change"] >= 60
            and not s.get("maintenance")
        ):
            cap = min(high, cap + min(10, max(1, int(high * 0.05))))
            s.update(status="recovering", reason="Sustained cooling")
        elif safe and prev == "recovering":
            s.update(status="recovering", reason="Stabilizing")
    else:
        s.update(status="healthy")
    if s.get("maintenance") and not s["isolate"]:
        s.update(status="inspection", reason="Repeated overheating, inspect cooling")
    if cap != old.get("cap", current) or current != cap:
        s["last_change"] = now
    s.update(
        cap=cap, blocked=bool(s.get("inspection") or s.get("maintenance") or s.get("urgent_latch"))
    )
    return s


def admitted(topology, now):
    # Pre-rollout agents have no thermal key. Enrollment is sticky after first observation.
    return "thermal" not in topology or eligible(topology["thermal"], now)


def topology_only(topology):
    return {k: v for k, v in topology.items() if k != "thermal"}


def projection(record, now):
    if not isinstance(record, dict) or not record:
        return {"blocked": True, "status": "unavailable", "reason": "Missing thermal heartbeat"}
    live = number(record.get("sample_at")) and -2 <= now - record["sample_at"] <= STALE
    if not live:
        return dict(record, status="unavailable", blocked=True, reason="Thermal telemetry stale")
    if (
        record.get("status") not in {"healthy", "recovering", "protecting"}
        or record.get("isolate") is not False
        or not number(record.get("core"))
        or not all(
            number(record.get(k))
            for k in ("cap", "enforced", "requested", "baseline", "minimum", "maximum")
        )
        or not 0
        < record["minimum"]
        <= record["requested"]
        <= record["cap"]
        <= min(record["maximum"], record["baseline"], CEILING)
        or not 0 < record["enforced"] <= record["cap"]
    ):
        return dict(record, blocked=True)
    return record
