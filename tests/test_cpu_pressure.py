import unittest
from unittest.mock import Mock, patch

from coresome.cpu_pressure import PressureWindow, admission_limit, evaluate_pressure
from coresome.workloads import InstancesManager


class PressureTests(unittest.TestCase):
    def test_idle_ignores_load_and_distinguishes_wait(self):
        window = PressureWindow()
        def read(t, io=0):
            return window.observe(t, 36, (5*t, 0, 0, 93*t, 2*t, 0, 0, 0), (0, io, 0))
        self.assertEqual(read(0)["state"], "warming")
        self.assertEqual(admission_limit(36, 4, read(20)), 30)
        self.assertEqual(read(25)["iowait"], 2)
        self.assertEqual(read(30, 30)["state"], "pressure")
        self.assertEqual(read(40, 16)["state"], "pressure")
        self.assertEqual(read(50)["state"], "pressure")
        self.assertEqual(read(80)["state"], "ready")
        self.assertEqual(read(120)["state"], "warming")

    def test_legacy_cpu_stall_hint_does_not_close_idle_host(self):
        raw = dict(state="pressure", utilization=5.17, cpu_some=28.68, iowait=0, io_full=0, memory_full=0)
        self.assertEqual(admission_limit(48, 4, evaluate_pressure(raw, {}, 0)), 41)
        last = evaluate_pressure(dict(raw, utilization=77), {}, 0)
        self.assertEqual(last["state"], "pressure")
        for t in (5, 15, 50, 65):
            last = evaluate_pressure(raw, last, t)
            self.assertEqual(last["state"], "pressure")
        self.assertEqual(evaluate_pressure(raw, last, 80)["state"], "ready")
        self.assertEqual(evaluate_pressure(dict(raw, cpu_some=None), {}, 80)["state"], "unavailable")

    def test_busy_or_stalled_hosts_pause_new_admissions(self):
        for counters, psi in [
            ((94,0,0,6,0,0,0,0), (0,0,0)),
            ((2,0,0,50,48,0,0,0), (0,0,0)),
            ((2,0,0,98,0,0,0,0), (0,15,0)),
            ((2,0,0,98,0,0,0,0), (0,0,8)),
        ]:
            window = PressureWindow()
            window.observe(0, 48, (0,)*8, psi)
            self.assertEqual(admission_limit(48, 4, window.observe(20,48,counters,psi)), 0)

    def test_docker_diagnostics_are_cached_but_filesystem_remains_live(self):
        manager = object.__new__(InstancesManager)
        manager.config = {}
        manager._docker = Mock(return_value=Mock(stdout='{"Type":"Images","Size":"2GB"}'))
        with patch("coresome.workloads.time.monotonic", side_effect=[100, 105, 401]), \
             patch("coresome.workloads.os.statvfs") as stats:
            stats.return_value = Mock(f_blocks=50, f_bfree=20, f_frsize=1024)
            self.assertEqual(manager.docker_storage_usage()["docker_filesystem_used_bytes"], 30720)
            stats.return_value.f_bfree = 10
            self.assertEqual(manager.docker_storage_usage()["docker_filesystem_used_bytes"], 40960)
            self.assertEqual(manager._docker.call_count, 1)
            manager.docker_storage_usage()
            self.assertEqual(manager._docker.call_count, 2)
