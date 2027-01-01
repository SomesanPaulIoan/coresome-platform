import unittest

from scripts.dual.timeline import both, duration, summarize, union


class TestKernelTimeline(unittest.TestCase):
    def test_merge_and_intersection(self):
        left = [(10, 20), (11, 19), (30, 40), (20, 21), (32, 35)]
        right = [(0, 14), (18, 32)]
        self.assertEqual(union(left), [(10, 21), (30, 40)])
        self.assertEqual(duration(left), 21)
        self.assertEqual(both(left, right), 9)
        self.assertEqual(both(left, []), 0)

    def test_same_device_concurrency_does_not_inflate_overlap(self):
        def event(cat, device, start, end, name):
            return {
                "ph": "X",
                "cat": cat,
                "args": {"device": device, "bytes": 512},
                "ts": start,
                "dur": end - start,
                "name": name,
            }

        t = summarize(
            [
                event("kernel", 0, 10, 20, "flash"),
                event("kernel", 0, 16, 30, "gemm"),
                event("kernel", 1, 20, 40, "flash"),
                event("gpu_memcpy", 0, 27, 35, "HtoD"),
                event("cuda_runtime", None, 10, 39, "cudaStreamSynchronize"),
            ]
        )
        self.assertTrue(t["available"])
        self.assertAlmostEqual(t["both_percent"], 100 / 3)
        self.assertEqual(t["boards"][0]["kernel_ms"], 0.020)
        self.assertEqual(t["boards"][0]["copy_under_kernel_ms"], 0.003)
        self.assertEqual(t["boards"][1]["unattributed_gap_ms"], 0.010)
        self.assertEqual(t["boards"][0]["physical_copy_bytes"], {"HtoD": 512})
        self.assertEqual(t["host_sync_ms"], 0.029)
        self.assertFalse(summarize([event("kernel", 0, 10, 20, "gemm")])["available"])
