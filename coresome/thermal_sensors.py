"""One bounded driver snapshot for the host, plus optional NVML thresholds."""

import csv
import ctypes as ct
import json
import math
import subprocess
from .power_profiles import UUID
from .thermal_policy import board_ceiling

COLUMNS = dict(
    uuid="uuid",
    model="name",
    bus="pci.bus_id",
    core="temperature.gpu",
    memory="temperature.memory",
    margin="temperature.gpu.tlimit",
    draw="power.draw",
    requested="power.limit",
    enforced="enforced.power.limit",
    minimum="power.min_limit",
    maximum="power.max_limit",
    fan="fan.speed",
    graphics_mhz="clocks.gr",
    memory_mhz="clocks.mem",
    utilization="utilization.gpu",
)
for key, name in (
    ("sw", "sw_thermal_slowdown"),
    ("hw", "hw_thermal_slowdown"),
    ("brake", "hw_power_brake_slowdown"),
):
    COLUMNS[key] = "clocks_event_reasons." + name
    COLUMNS[key + "_us"] = "clocks_event_reasons_counters." + name


def query(fields=COLUMNS, *, uuid=None):
    if uuid is not None and not UUID.fullmatch(uuid):
        raise ValueError("Invalid sensor UUID")
    output = subprocess.check_output(
        [
            "/usr/bin/nvidia-smi",
            *(["-i", uuid] if uuid is not None else []),
            "--query-gpu=" + ",".join(fields.values()),
            "--format=csv,noheader,nounits",
        ],
        timeout=3,
        text=True,
    )
    records = {}
    for row in csv.reader(output.splitlines(), skipinitialspace=True):
        if not row or not UUID.fullmatch(row[0]) or len(row) != len(fields):
            continue
        uuid = row[0]
        if uuid in records:
            raise ValueError("Duplicate physical GPU")
        item = {}
        for key, raw in zip(fields, row):
            if key == "uuid":
                continue
            if key in ("model", "bus"):
                v = raw[:80]
            elif raw in ("Active", "Not Active"):
                v = raw == "Active"
            else:
                try:
                    v = float(raw)
                    if not math.isfinite(v):
                        v = None
                except ValueError:
                    v = None
            item[key] = v
        records[uuid] = item
    return records


class _FanSpeed(ct.Structure):
    _fields_ = [("version", ct.c_uint), ("fan", ct.c_uint), ("speed", ct.c_uint)]


def slowest_fan(lib, device):
    """Use the lowest physical tachometer reading, independent of requested duty."""
    if not hasattr(lib, "nvmlDeviceGetFanSpeedRPM") or not hasattr(lib, "nvmlDeviceGetNumFans"):
        return None
    count = ct.c_uint()
    if lib.nvmlDeviceGetNumFans(device, ct.byref(count)) or not 1 <= count.value <= 16:
        return None
    values = []
    for channel in range(count.value):
        speed = _FanSpeed(ct.sizeof(_FanSpeed) | (1 << 24), channel, 0)
        if lib.nvmlDeviceGetFanSpeedRPM(device, ct.byref(speed)) or speed.speed > 30000:
            return None
        values.append(speed.speed)
    return min(values)


def thresholds(records):
    lib = ct.CDLL("libnvidia-ml.so.1")
    if lib.nvmlInit_v2():
        raise RuntimeError("NVML initialization failed")
    try:
        for uuid, item in records.items():
            dev = ct.c_void_p()
            if lib.nvmlDeviceGetHandleByUUID(uuid.encode(), ct.byref(dev)):
                item["failure"] = "NVML device unavailable"
                continue
            for key, kind in (("memory_max", 2), ("core_max", 3), ("slowdown_max", 1)):
                value = ct.c_uint()
                result = lib.nvmlDeviceGetTemperatureThreshold(dev, kind, ct.byref(value))
                item[key] = value.value if result == 0 and 1 <= value.value <= 150 else None
                if result not in (0, 3, 13):
                    item["failure"] = "NVML threshold query failed"
            item["min_fan_rpm"] = slowest_fan(lib, dev)
            # NVML exposes no portable hotspot reading on this fleet.
            item["hotspot"] = None
    finally:
        lib.nvmlShutdown()


def set_limit(uuid, watts, *, host_id=None, model=None, role=None):
    if (
        not UUID.fullmatch(uuid)
        or type(watts) is not int
        or not 1 <= watts <= board_ceiling(host_id, uuid, model, role)
    ):
        raise ValueError("Invalid power command")
    subprocess.run(
        ["/usr/bin/nvidia-smi", "-i", uuid, "-pl", str(watts)],
        timeout=3,
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


if __name__ == "__main__":
    rows = query()
    thresholds(rows)
    print(json.dumps(rows, allow_nan=False))
