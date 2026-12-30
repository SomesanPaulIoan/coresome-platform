"""Host-wide cumulative counters. No process names or tenant data leave the host."""
from collections import deque
import math
import time
from pathlib import Path


_COUNTERS = ("utilization", "iowait", "cpu_some", "io_full", "memory_full")


def evaluate_pressure(metrics, previous, now):
    """Apply fleet policy to raw rolling measurements, including older agents' hints."""
    state = metrics.get("state")
    if state not in ("ready", "pressure"):
        return {"state": "warming" if state == "warming" else "unavailable"}
    values = [metrics.get(k) for k in _COUNTERS]
    if not all(type(v) in (int, float) and 0 <= v <= 100 for v in values):
        return {"state": "unavailable"}
    busy, wait, cpu, io, memory = values
    result = {k: metrics[k] for k in _COUNTERS}
    if "window_s" in metrics:
        result["window_s"] = metrics["window_s"]
    # A quota-limited cgroup can register CPU "some" even on a nearly idle
    # machine. Require host-wide occupancy as corroboration for that signal.
    blocked = previous.get("state") == "pressure"
    if busy >= 90 or (busy >= 75 and cpu >= 25) or io >= 10 or memory >= 5 or wait >= 25:
        blocked = True
    elif blocked and busy < 80 and (busy < 60 or cpu < 15) and io < 5 and memory < 2 and wait < 15:
        recovered = previous.get("recovered_at", now)
        if now - previous.get("sample_at", now) > 30 or recovered > now:
            recovered = now
        blocked = now - recovered < 30
        if blocked:
            result["recovered_at"] = recovered
    if blocked:
        result["sample_at"] = now
    result["state"] = "pressure" if blocked else "ready"
    return result


class PressureWindow:
    def __init__(self):
        self.samples = deque()
        self.last = {}

    def observe(self, now, threads, counters, psi):
        if self.samples and (
            self.samples[-1][1] != threads or not 0 < now - self.samples[-1][0] <= 30
            or any(a < b for i, (a, b) in enumerate(zip(counters, self.samples[-1][2])) if i != 4)
        ):
            self.samples.clear()
        self.samples.append((now, threads, counters))
        while len(self.samples) > 1 and now - self.samples[1][0] >= 60:
            self.samples.popleft()
        start, _, previous = self.samples[0]
        if now - start < 20:
            return {"state": "warming"}
        # Linux iowait can decrease. Do not count it as work or double count guest ticks.
        delta = [max(0, a-b) for a,b in zip(counters, previous)]
        total = sum(delta)
        if not total or len(delta) != 8 or not all(0 <= p <= 100 for p in psi):
            return {"state": "unavailable"}
        busy = 100 * (total - delta[3] - delta[4]) / total
        wait = 100 * delta[4] / total
        cpu, io, memory = psi
        metrics = dict(state="ready", window_s=round(now-start, 1),
                       utilization=round(busy, 2), iowait=round(wait, 2),
                       cpu_some=cpu, io_full=io, memory_full=memory)
        self.last = evaluate_pressure(metrics, self.last, now)
        return self.last



_window = PressureWindow()


def sample(threads):
    def stall(name, kind):
        line = next(s for s in Path("/proc/pressure", name).read_text().splitlines()
                    if s.startswith(kind + " "))
        return float(dict(x.split("=") for x in line.split()[1:])["avg60"])
    try:
        with open("/proc/stat") as source:
            counters = tuple(map(int, source.readline().split()[1:9]))
        return _window.observe(time.monotonic(), threads, counters,
                               (stall("cpu", "some"), stall("io", "full"), stall("memory", "full")))
    except (OSError, ValueError, KeyError, StopIteration):
        return {"state": "unavailable"}


def admission_limit(threads, reserve, metrics):
    """Live upper bound, independent of the static commitment budget."""
    if metrics.get("state") != "ready":
        return 0
    if evaluate_pressure(metrics, {}, 0)["state"] != "ready":
        return 0
    return max(0, threads - reserve - max(1, math.ceil(threads * metrics["utilization"] / 100)))
