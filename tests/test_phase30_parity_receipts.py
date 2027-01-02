"""Re-audit known media when the operator explicitly supplies the private directories."""
import json
import os
from pathlib import Path
import unittest


class ScopeAudit(unittest.TestCase):
    def test_one_interval_only(self):
        from scripts.phase30parity.verify import closed, q
        record = dict(mode="rotation", billing_group="video30parity-", rig="rig3", count=2,
                      devices=["a","b"], exact_devices=True, manifest=q.caps.WAN_IMAGE,
                      local=q.caps.CLASSIC_CREATIVE_IMAGE, pins=dict([q.caps.WAN_CACHE]),
                      mining_restored=True, storage_released=True, unaffected_miners=4, ready_seconds=1200.,
                      closed_intervals=1, intervals=[dict(stopped_at="closed",count=2,seconds=1200.)])
        self.assertAlmostEqual(closed(record),.18)
        for override in (dict(storage_released=False), dict(mining_restored=False), dict(unaffected_miners=3),
                         dict(count=3), dict(closed_intervals=2), dict(ready_seconds=1100.), dict(pins={}),
                         dict(devices=["a","a"]), dict(local=q.caps.WAN_IMAGE)):
            with self.assertRaises(ValueError):
                closed(dict(record, **override))

    @unittest.skipUnless(os.environ.get("PARITY_HISTORY"),"requires signed trial archives")
    def test_dense_history(self):
        from scripts.phase30parity.verify import cat_run,read_latent
        for rig,name in (("rig2","rig2-buffer"),("rig3","rig3-guided-b")):
            folder = Path(os.environ["PARITY_HISTORY"])/"LongCatDual"/name
            d = json.loads((folder/"trial.json").read_bytes())
            latent = read_latent((folder/"dual-31100.npz").read_bytes(),5)
            profile = d["profiles"][0]
            record = dict(d, profiles=[dict(profile,runs=profile["runs"][:1])])
            result = cat_run(record,rig,latent,frames=17)
            self.assertGreater(result["branch_span_overlap_s"],0)
            self.assertLessEqual(result["branch_span_overlap_s"],result["denoise_s"])
            with self.assertRaises(ValueError):
                cat_run(record,rig,latent)  # 17 pictures must never qualify as a 33-picture trial
            profile["runs"][0]["steps"][1]["streams"][1]["start"] = 100000000
            with self.assertRaises(ValueError):
                cat_run(record,rig,latent,frames=17)

    @unittest.skipUnless(os.environ.get("PARITY_HISTORY"),"requires signed trial archives")
    def test_expert_continuity(self):
        from scripts.phase30parity.verify import wan_run,read_latent
        root = Path(os.environ["PARITY_HISTORY"])/"phase30"/"Profile"/"rig3-2-i2v-replay"
        worker = json.loads((root/"trial.json").read_bytes())
        latent = read_latent((root/"fp8-31100.npz").read_bytes(),5)
        worker["runs"] = worker["runs"][:1]
        self.assertEqual(wan_run(worker,"i2v",latent)["stages"],[15,25])
        stage = worker["runs"][0]["stages"][1]
        stage["steps"][1]["cfg"] = 4
        with self.assertRaises(ValueError):
            wan_run(worker,"i2v",latent)
        stage["steps"][1]["cfg"] = 3.5
        stage["initial_sha256"] = "0"*64
        with self.assertRaises(ValueError):
            wan_run(worker,"i2v",latent)
