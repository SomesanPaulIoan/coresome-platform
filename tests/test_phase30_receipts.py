from importlib.util import find_spec
from pathlib import Path
import tempfile
import unittest
import zipfile


@unittest.skipUnless(all(find_spec(k) for k in ("torch","av","cv2","numpy")),"Requires private media tools")
class Evidence(unittest.TestCase):
    def test_adapter_room_requires_two_matched_seed_pairs(self):
        from scripts.phase30profile.blind import adapter_record
        runs=[dict(seed=s,name=f"{arm}-{s}",initial=str(s))
              for s in (31100,72103) for arm in ("dual","step16")]
        report=dict(runs=runs,adapter_outcome="returned")
        view=adapter_record(report)
        self.assertEqual(view["seeds"],[31100,72103])
        self.assertEqual(len(view["runs"]),4)
        self.assertTrue(all(not r["diagnostic"] for r in view["runs"]))
        self.assertNotIn("diagnostic",runs[0])
        for changed in (dict(report,adapter_outcome="skipped"),dict(report,runs=runs[:-1]),
                        dict(report,runs=runs+[runs[0]]),
                        dict(report,runs=[dict(runs[0],initial="different")]+runs[1:]),
                        dict(report,runs=[dict(runs[0],name="mixed-31100")]+runs[1:]),
                        dict(report,runs=[dict(runs[0],seed=72103)]+runs[1:])):
            with self.subTest(changed=changed),self.assertRaises(ValueError):
                adapter_record(changed)

    def test_nested_events_and_accounting(self):
        from scripts.phase30profile.receipts import measure_steps
        board=dict(peak_c=75,peak_mib=19233,profile=dict(observed_joules=134,observed_seconds=1.5))
        events=[dict(block_calls=48,block_ms=950,self_ms=820,cross_ms=8) for i in range(2)]
        one=dict(wall_s=2,cuda=events,hops=[dict(src=0,dst=1,one_way=100,seconds=.02)]*2)
        stage=dict(steps=[one],blocks=[48,48],measure=dict(complete=True,wall_s=2.1,boards=[board]*2),
                   post=[dict(peak_allocated=35,peak_reserved=41)]*2,pre=[dict(allocated=6)]*2)
        d=measure_steps([stage],2,"longcat")
        self.assertAlmostEqual(d["gpu_event_details"][0]["self_s"],1.64)
        self.assertEqual(d["staged_bytes_each_direction"],200)
        self.assertAlmostEqual(d["bridges_s"],.04)
        self.assertEqual(d["boards"][0]["peak_extra_allocator_bytes"],29)
        one["hops"].pop()
        with self.assertRaises(ValueError):
            measure_steps([stage],2,"longcat")
        stage["blocks"]=[96,0]
        with self.assertRaises(ValueError):
            measure_steps([stage],2,"longcat")

    def test_private_key_and_timestamps_outside_room(self):
        from scripts.phase30profile.blind import package
        with tempfile.TemporaryDirectory() as work:
            root=Path(work)
            room=root/"screen"
            room.mkdir()
            (room/"index.html").write_text("room")
            assignment=root/"assignment.json"
            assignment.write_text("hidden")
            (room/"shortcut").symlink_to(assignment)
            package(room,root/"room.zip")
            with zipfile.ZipFile(root/"room.zip") as z:
                self.assertEqual(z.namelist(),["index.html"])
                self.assertEqual(z.infolist()[0].date_time,(1980,1,1,0,0,0))
            with self.assertRaises(FileExistsError):
                package(room,root/"room.zip")
