"""Host-wide cumulative counters. No process names or tenant data leave the host."""
from collections import deque
import math
import time
from pathlib import Path


class PressureWindow:
    def __init__(self):
        self.samples = deque()
        self.blocked = False
        self.recovered_at = None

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
        # CPU some and IO/memory full are 60s stall percentages. Never evict
        # committed work. Reopen after 30s continuously below the lower band.
        if busy >= 90 or cpu >= 25 or io >= 10 or memory >= 5 or wait >= 25:
            self.blocked = True
        if busy < 80 and cpu < 15 and io < 5 and memory < 2 and wait < 15:
            if self.recovered_at is None:
                self.recovered_at = now
            if now - self.recovered_at >= 30:
                self.blocked = False
        else:
            self.recovered_at = None
        return dict(state="pressure" if self.blocked else "ready",
                    window_s=round(now-start, 1), utilization=round(busy, 2),
                    iowait=round(wait, 2), cpu_some=cpu, io_full=io, memory_full=memory)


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
    values = [metrics.get(k) for k in ("utilization", "iowait", "cpu_some", "io_full", "memory_full")]
    if not all(isinstance(v, (int,float)) and 0 <= v <= 100 for v in values):
        return 0
    busy, wait, cpu, io, memory = values
    if busy >= 90 or cpu >= 25 or io >= 10 or memory >= 5 or wait >= 25:
        return 0
    return max(0, threads - reserve - max(1, math.ceil(threads * busy / 100)))
