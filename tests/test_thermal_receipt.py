import json
import unittest
from unittest.mock import patch

from scripts.thermal_recovery.host_receipt import check_miner, summarize


class Receipt(unittest.TestCase):
    def test_hashrate_and_shares_are_separate_and_no_raw_messages_escape(self):
        lines = [json.dumps({"__REALTIME_TIMESTAMP": "1798663838134010", "_PID": "1", "MESSAGE": m})
                 for m in ("Started miner", 'event=large.progress proof_per_sec="146.45 T/s"',
                           "event=submit.ack accepted=true secret", "event=submit.ack accepted=false",
                           "ignored accepted=true", [1, 2, 3], "Stopped miner")]
        self.assertEqual(summarize(lines), dict(accepted=1, rejected=1, starts=1, stops=1,
                                               latest_ths=146.45, last_accepted="2026-12-30T20:50:38.134+00:00"))

    def test_no_sample_is_distinct_from_zero_hashrate(self):
        d = summarize([])
        self.assertIsNone(d["latest_ths"])
        self.assertIsNone(d["last_accepted"])
        self.assertEqual(d["accepted"], 0)

    @patch("scripts.thermal_recovery.host_receipt.command")
    def test_only_the_expected_worker_may_own_the_cuda_context(self, run):
        worker = "PID COMMAND\n8 miner-cuda13\n9 miner-cuda13"
        for visible, clients, isolated, owned in (
            ("GPU-a", "GPU-b, 3\nGPU-a, 8", True, True),
            ("GPU-a\nGPU-b", "GPU-a, 8", False, True),
            ("GPU-a", "GPU-a, 8\nGPU-a, 23", True, False),
            ("GPU-a", "GPU-a, 23", True, False),
            ("GPU-a", "", True, False),
        ):
            run.side_effect = ["a"*64, visible, worker, clients]
            row = check_miner("GPU-a", "a"*64)
            self.assertEqual((row["sole_visible_uuid"], row["sole_cuda_miner"]), (isolated, owned))

    @patch("scripts.thermal_recovery.host_receipt.command", return_value="")
    def test_unknown_container_is_never_entered(self, run):
        with self.assertRaises(RuntimeError):
            check_miner("GPU-a", "b"*64)
        self.assertEqual(run.call_count, 1)
