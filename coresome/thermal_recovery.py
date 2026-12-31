"""Per-board core-temperature stop. Never clears a hardware inspection latch."""

CORE_STOP = 80
COOL_SECONDS = 300
MAX_GAP = 12


def protect(old, state, sensor, now, role, *, safe, fault, minimum, reset):
    """Run after the adaptive law. An idle cool interval cannot authorize extra watts."""
    state.pop("resume_miner", None)
    if state.get("inspection"):
        state.pop("cooldown", None)
        return
    trip = sensor["core"] >= CORE_STOP
    held = old.get("cooldown")
    if not held and not trip:
        return

    # No restart across a gap in supervision, a second trip, or an independent fault.
    # Require positive fan feedback at the trip. Zero-RPM idle is normal on these cards.
    gap = reset or not 0 < now - old.get("at", -100) <= MAX_GAP
    fan = sensor.get("fan")
    powered = sensor["requested"] == sensor["enforced"]
    repeated = trip and not held and now - old.get("last_core_stop", -3600) < 3600
    failed = (
        gap or fault or not powered
        or type(fan) not in (int, float) or not 0 <= fan <= 100
        or any(sensor.get(k) is not False for k in ("hw", "sw", "brake"))
        or (trip and not fan)
        or (held and sensor["requested"] != minimum)
        or (trip and held and (held.get("cooled") or now - held["at"] >= 15))
        or repeated
    )
    state.update(cap=minimum, blocked=True, urgent_latch=True, isolate=True,
                 status="critical", reason="Core stop, waiting for stable cooling")
    state.pop("admission_since", None)
    if failed:
        state.update(inspection=True, reason="Core stop with unsafe or incomplete recovery")
        if repeated and powered and sensor["requested"] == minimum and not gap and not fault:
            state["reason"] = "Second core stop within one hour at minimum power, inspect cooling"
        state.pop("cooldown", None)
        return
    if not held:
        state["last_core_stop"] = now
        state["cooldown"] = {"at": now, "mining": role == "mining"}
        return
    data = state["cooldown"] = dict(held)
    if not trip:
        data["cooled"] = True
    if not safe or role != "idle":
        data.pop("since", None)
        return
    if now - data.setdefault("since", now) < COOL_SECONDS:
        return
    state.pop("cooldown")
    state.pop("cool", None)
    state.update(isolate=False, status="protecting", last_change=now,
                 reason="Verifying stability at minimum power", resume_miner=data["mining"])


def driver_incident(old, sensor):
    """Classify a driver report for the operator. Neither path clears an interlock."""
    xid = sensor["xid"]
    previous = old.get("last_xid") or next(
        (e.get("xid") for e in reversed(old.get("events") or []) if e.get("xid")), None
    )
    if previous or sensor.get("xid_count", 1) > 1:
        return "Recurrent driver errors, investigate hardware and PCIe before return"
    if xid == 32:
        return "First observed Xid 32, inspect PCIe and verify CUDA and mining before return"
    return "Driver Xid, physical inspection required"
