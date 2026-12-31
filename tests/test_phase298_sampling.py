"""Acceptance of private sampling requests and local audio settings."""
import unittest

from coresome import creator_music
from scripts.phase298.trials import budget


class Sampling(unittest.TestCase):
    def test_isolation_is_evidence_of_a_failed_fleet_gate(self):
        from pathlib import Path
        import tempfile
        from unittest.mock import patch
        from scripts.phase297 import reconcile as ledger
        boards = {ledger.alias(str(i)):dict(miner=str(i), orphan=False, claimed=False, hashrate=1,
                      limit=295, thermal="normal", eligible=True) for i in range(20)}
        first = dict(utc="2026-12-31T12:00:00+00:00", boards=boards)
        key = ledger.alias("1")
        final = dict(boards)
        final[key] = dict(boards[key], miner=None, thermal="inspection", eligible=False)
        safety = dict(status="inspection", blocked=True, isolate=True, reason="Inspection", bus="fixture",
                      last_event_at=10)
        view = dict(instances=[], hosts=[], gpus=[dict(uuid="1", host_id="rig3", state="AVAILABLE",thermal=safety)])
        with tempfile.TemporaryDirectory() as work, patch.object(ledger,"snapshot",return_value=dict(boards=final)), \
                patch.object(ledger,"TARGETS",[]), patch.object(ledger,"ControlBridge") as connect:
            connect.return_value.request.side_effect=lambda method,path: (200,view if path.endswith("overview") else {"intervals":[]})
            with self.assertRaises(AssertionError):
                ledger.audit(first, Path(work))
            result = ledger.audit(first, Path(work), diagnose_inspection=True)
            self.assertFalse(result["all_mining"])
            self.assertEqual(result["unique_miners"],19)
            self.assertEqual(list(result["independent_inspection_holds"]),[key])
            safety["isolate"]=False
            with self.assertRaises(AssertionError):
                ledger.audit(first, Path(work), diagnose_inspection=True)
            safety["isolate"]=True
            final[key]["orphan"]=True
            with self.assertRaises(AssertionError):
                ledger.audit(first, Path(work), diagnose_inspection=True)

    def test_controller_timeout_retries_read_and_termination_never_create(self):
        from unittest.mock import patch, Mock
        from scripts.phase298 import trials
        for action, path in (("GET","/api/v1/usage"),("POST","/api/v1/instances/fixture/terminate"),
                             ("POST","/api/v1/instances")):
            broken, recovered = Mock(), Mock()
            broken.request.side_effect = TimeoutError("no response")
            recovered.request.return_value = (200, {"ok":True})
            with patch.object(trials.q, "ControlBridge",side_effect=[broken,recovered]) as connect, patch.object(trials.time,"sleep"):
                client = trials.Bridge()
                try:
                    if path.endswith("/instances"):
                        with self.assertRaises(TimeoutError):
                            client.request(action,path)
                        self.assertEqual(connect.call_count,1)
                        recovered.request.assert_not_called()
                    else:
                        self.assertEqual(client.request(action,path), (200,{"ok":True}))
                        recovered.request.assert_called_once_with(action,path)
                    broken.request.assert_called_once_with(action,path)
                finally:
                    client.close()

    def test_sampler_bracket_keeps_reference_seed_and_grid(self):
        from pathlib import Path
        import hashlib
        import json
        import tempfile
        from types import SimpleNamespace
        from scripts.phase298.trials import Trial, ORIGINAL
        with tempfile.TemporaryDirectory() as work:
            data = Path(work)
            source = data/"phase298/rig1-campaign/turn.mp4"
            original = data/"phase298/rig1-coverage/pan.mp4"
            for f in source,original:
                f.parent.mkdir(parents=True)
                f.write_bytes(f.name.encode())
            def sha(f):
                return hashlib.sha256(f.read_bytes()).hexdigest()
            first = dict(output=original.name,sampler="uni_pc",scheduler="simple",guidance=5,
                         seed=29843,steps=20,shift=5,target=[1024,576,129],context_frames=9,source="turn.mp4",
                         prompt="Continue walking in the same direction")
            prior = dict(mining_restored=True,storage_released=True,guard=False,
                input_sha256={"turn.mp4":sha(source),"wan.py":ORIGINAL},
                artifacts={"pan.mp4":sha(original)},batches=[dict(shots=[first])])
            (original.parent/"trial.json").write_text(json.dumps(prior))
            args = SimpleNamespace(data=data,rig="rig1",count=1,mode="study")
            trial = Trial(args)
            compile(trial.script(["one"]),"fixture","exec")
            self.assertEqual(len(trial.batches),3)
            for batch in trial.batches:
                shot, = batch
                self.assertEqual([shot[k] for k in ("seed","target","overlap","prompt","steps")],
                                 [29843,[1024,576,129],9,first["prompt"],20])
                self.assertEqual(shot["sampling"][1:],["simple",3.5])
            source.write_bytes(b"changed")
            with self.assertRaises(AssertionError):
                Trial(args)

    def test_tempo(self):
        params = dict(prompt="instrumental", seed=5, seconds=30)
        self.assertNotIn("bpm", creator_music.settings(params))
        self.assertEqual(creator_music.settings(dict(params, bpm=88))["bpm"], 88)
        self.assertEqual(creator_music.settings(dict(params, bpm=120))["bpm"], 120)
        for bpm in (True, 20, "120", 242, 120.5):
            with self.assertRaises(ValueError):
                creator_music.settings(dict(params, bpm=bpm))

    def test_no_spend_if_uncertain_or_over_cap(self):
        row = dict(name="video298-rig2-abc", stopped_at=None, gpu_count=4, billable_seconds=900)
        with self.assertRaises(ValueError):
            budget([row], "rig1", 1, 40)
        row["stopped_at"] = 1
        self.assertEqual(budget([row], "rig1", 1, 40), 350000)
        with self.assertRaises(ValueError):
            budget([row], "rig4", 5, 40)
