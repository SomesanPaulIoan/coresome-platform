"""One-shot, fail-closed review of isolated core temperature excursions.

A review is supplementary evidence attached at the first emergency sample.
The durable interlock remains set throughout observation and the mining trial.
Never synthesize eligibility from a later, cool snapshot.
"""

from __future__ import annotations

from .thermal_policy import STABLE_SECONDS, number

COUNTERS = ("hw_us", "sw_us", "brake_us")
MAX_GAP = 7.5  # One five-second host cycle plus scheduling tolerance.
LEASE_SECONDS = 3
TRIAL_SECONDS = 120
TIMEOUT = 240


def sound(r, limits):
    """Require the channels used to distinguish cooling from a hardware fault."""
    if (
        r.get("failure")
        or r.get("xid")
        or r.get("absent")
        or any(r.get(k) is not False for k in ("hw", "sw", "brake"))
        or any(not number(r.get(k)) or r[k] != 0 for k in COUNTERS)
        or any(
            not number(r.get(k))
            for k in (
                "core",
                "margin",
                "fan",
                "draw",
                "minimum",
                "requested",
                "enforced",
            )
        )
        or not 0 < r["core"] < 150
        or r["margin"] <= limits["margin"]
        or not 0 <= r["fan"] <= 100
        or (r["core"] >= 60 and r["fan"] == 0)
        or not 0 <= r["draw"] <= r["requested"] + 5
        or not 0 < r["minimum"] <= r["enforced"] <= r["requested"]
    ):
        return False
    for name in ("memory", "hotspot"):
        value = r.get(name)
        bound = limits[name]
        if name == "memory" and number(r.get("memory_max")):
            bound = min(bound, r["memory_max"])
        if value is not None and (not number(value) or not 0 < value <= bound - 6):
            return False
    return True


def isolated(prior, s, r, limits, now):
    """Only a measured, single host-temperature trip below device limits."""
    return (
        s.get("status") == "critical"
        and s.get("role") == "mining"
        and prior.get("status") in ("healthy", "protecting", "recovering")
        and not any(
            prior.get(k)
            for k in (
                "inspection",
                "blocked",
                "isolate",
                "maintenance",
                "episodes",
                "remote_passed_at",
                "lost_count",
                "danger_since",
                "urgent_latch",
            )
        )
        and number(prior.get("at"))
        and 0 < now - prior["at"] <= MAX_GAP
        and number(prior.get("coverage_since"))
        and now - prior["coverage_since"] >= 60
        and sound(r, limits)
        and r["fan"] > 0
        and r["core"] == limits["critical"]
        and all(
            number(r.get(k)) and r[k] > r["core"] for k in ("core_max", "slowdown_max")
        )
        and number(prior.get("cap"))
        and r["requested"] == r["enforced"] == prior["cap"]
        and r["requested"] > r["minimum"]
        and r["draw"] >= 0.8 * r["enforced"]
        and len(s.get("episodes", [])) == 1
    )


def safe_floor(r, limits):
    return (
        sound(r, limits)
        and r["requested"] == r["enforced"] == r["minimum"]
        and r["core"] <= limits["target"]
        and r["margin"] >= limits["margin"] + 3
    )


def review_reason(row, live, now, *, owned, permitted):
    """Empty only for a currently actionable review. No legacy latch conversion."""
    if not row.get("inspection") or not row.get("review_id"):
        return (
            "Physical inspection required"
            if row.get("inspection")
            else "No isolated excursion"
        )
    if row.get("trial"):
        return "Review already in progress"
    if not permitted:
        return "No current scheduler authorization for this incident"
    if (
        owned
        or live.get("role") != "idle"
        or row.get("role") != "idle"
        or not live.get("blocked")
        or not live.get("isolate")
        or live.get("status") != "inspection"
        or live.get("review_id") != row["review_id"]
        or not 0 <= now - row["at"] <= MAX_GAP
        or not safe_floor(live, live["limits"])
        or not number(row.get("cool"))
        or now - row["cool"] < STABLE_SECONDS
        or live["core"] >= live["limits"]["recover"]
    ):
        return (
            "Require unclaimed idle GPU, verified minimum power and five cool minutes"
        )
    return ""


def fail(row, reason):
    row.pop("review_id", None)
    row.pop("trial", None)
    row.update(inspection=True, isolate=True, blocked=True, reason=reason)


def guard(row, r, limits, now, *, reset, previous, authorized):
    """The ordinary controller independently revokes a missed or unsafe trial."""
    if not row.get("review_id"):
        return False
    trial = row.get("trial")
    if (
        reset
        or not 0 < now - previous["at"] <= MAX_GAP
        or not row.get("inspection")
        or row["status"] != "inspection"
        or row.get("maintenance")
        or not safe_floor(r, limits)
        or row["role"] not in ("mining", "idle")
        or (not trial and previous.get("role") == "idle" and row["role"] != "idle")
    ):
        fail(row, "Thermal review invalidated. Physical inspection required")
        return False
    if not trial:
        row["reason"] = "Isolated core excursion awaiting supervised review"
        return False
    if (
        not authorized
        or not 0 <= now - trial["seen"] <= LEASE_SECONDS
        or not 0 <= now - trial["started"] < TIMEOUT
        or (row["role"] == "mining" and not trial.get("consumed"))
        or (trial.get("container") and row["role"] != "mining")
    ):
        fail(row, "Supervision lost. Physical inspection required")
        return False
    row["reason"] = "Supervised minimum-power mining trial"
    return True


def observe(trial, reading, limits, now, container, accepted_at):
    """Record a single supervised reading. Idle samples never earn a pass."""
    if (
        not 0 <= now - trial["seen"] <= LEASE_SECONDS
        or not 0 <= now - trial["started"] < TIMEOUT
        or not safe_floor(reading, limits)
        or reading["minimum"] != trial["floor"]
        or (trial.get("container") and container != trial["container"])
    ):
        raise ValueError("Unsafe or interrupted thermal trial")
    trial["seen"] = now
    trial["peak"] = max(trial["peak"], reading["core"])
    trial["samples"] += 1
    if container:
        trial["container"] = container
    if trial.get("fan_started") and not reading["fan"]:
        raise ValueError("Cooling response lost")
    if not container or reading["draw"] < 0.8 * trial["floor"]:
        trial.pop("loaded", None)
        return False
    trial.setdefault("loaded", now)
    if not reading["fan"]:
        if now - trial["loaded"] >= 5:
            raise ValueError("Cooling response lost")
        return False
    trial["fan_started"] = True
    return (
        now - trial["loaded"] >= TRIAL_SECONDS
        and number(accepted_at)
        and accepted_at > trial["wall"]
    )
