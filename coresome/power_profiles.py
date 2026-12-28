"""Per-board policy for the host agent. Customer workloads never supply power settings."""
import csv
import math
import os
from pathlib import Path
import re
import stat
import time

UUID = re.compile(r"GPU-[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", re.I)
TABLE = Path("/etc/coresome/mining-gpus.tsv")


def policy(config, table=TABLE):
    with os.fdopen(os.open(table, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)) as src:
        status = os.fstat(src.fileno())
        if not stat.S_ISREG(status.st_mode) or status.st_uid != 0 or status.st_mode & 0o022:
            raise ValueError("The GPU profile must be an operator-owned file.")
        return parse(src, config.get("ai_power_limit_w_by_uuid", {}))


def parse(rows, overrides):
    if not isinstance(overrides, dict):
        raise ValueError("Invalid host GPU profile.")
    result = {}
    for row in csv.reader(rows, delimiter="|"):
        if not row or row[0].startswith("#"):
            continue
        if len(row) < 4 or not UUID.fullmatch(row[0]) or row[0] in result or not row[3].isdigit():
            raise ValueError("Invalid or duplicate board in GPU profile.")
        uuid, mining = row[0], int(row[3])
        # Without a separately validated lower AI setting, retain the installed, tested ceiling.
        ai = overrides.get(uuid, mining)
        if type(ai) is not int or not 0 < ai <= mining:
            raise ValueError("The AI limit must be within the approved board envelope.")
        result[uuid] = dict(mining=mining, ai=ai)
    if not result or set(overrides) - result.keys():
        raise ValueError("GPU profile does not match the operator inventory.")
    return result


class PowerProfiles:
    def __init__(self, config, command):
        self.command = command
        self.config = config

    def apply(self, devices, role, *, verify_only=False):
        if not devices:
            return
        profiles = policy(self.config)
        if role not in ("ai", "mining") or len(set(devices)) != len(devices) or set(devices) - profiles.keys():
            raise ValueError("Unrecognized GPU power assignment.")
        from . import thermal_host
        if thermal_host.ENABLED.exists():
            return thermal_host.transition(profiles, devices, role, verify_only)
        query = ["/usr/bin/nvidia-smi", "--query-gpu=uuid,power.limit,power.min_limit,power.max_limit",
                 "--format=csv,noheader,nounits"]

        def read():
            limits = {}
            rows = self.command(query, timeout=10).stdout.splitlines()
            for row in csv.reader(rows, skipinitialspace=True):
                if row[0] not in devices:
                    continue
                uuid, current, lower, upper = row
                values = tuple(map(float, (current, lower, upper)))
                want = profiles[uuid][role]
                if (uuid in limits or not all(math.isfinite(v) for v in values)
                        or not values[1] <= want <= values[2]):
                    raise ValueError("GPU profile is outside the hardware envelope.")
                limits[uuid] = values[0]
            if limits.keys() != set(devices):
                raise ValueError("A claimed GPU is missing from power telemetry.")
            return {u: profiles[u][role] for u, current in limits.items() if current != profiles[u][role]}

        pending = read()
        if not pending:
            return
        if not verify_only:
            for uuid, watts in pending.items():
                self.command(["/usr/bin/nvidia-smi", "-i", uuid, "-pl", str(watts)], timeout=15)
            for _ in range(5):
                time.sleep(.25)
                if not read():
                    return
        raise RuntimeError("The assigned GPU power profile did not verify.")
