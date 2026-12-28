"""Ensure private native probes never alter the commercial profile."""
import ast
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from scripts.phase24_2.native_candidate import SCOPES, candidate
from coresome import creator_capabilities as caps


class PrivateCandidateTests(unittest.TestCase):
    def test_isolated_worker_sizes_and_crops(self):
        for name in ("t2v-4090-4", "t2v-5080-6"):
            scope = SCOPES[name]
            for case, native, delivery in (("hd-horizontal",[1920,1088],[1920,1080]),
                                           ("hd-vertical",[1088,1920],[1080,1920])):
                with self.subTest(case=case, renderer=scope.renderer), tempfile.TemporaryDirectory() as work:
                    probe = ast.parse(candidate(scope, case))
                    files = next(ast.literal_eval(stmt.value) for stmt in probe.body
                                 if isinstance(stmt, ast.Assign) and stmt.targets[0].id == "MODULES")
                    for filename, code in files.items():
                        (Path(work) / filename).write_text(code)
                    result = json.loads(subprocess.check_output([sys.executable, "-B", "-c",
                        "import json, creator_capabilities as c; print(json.dumps(c.studio_resolution("
                        f"dict(aspect='isolated-crop',length=9), {scope.renderer!r})))"], cwd=work))
                    self.assertEqual([result["width"],result["height"]],native)
                    self.assertEqual([result["output_width"],result["output_height"]],delivery)
                    with self.assertRaises(ValueError):
                        caps.studio_resolution({"aspect":"isolated-crop","length":9},scope.renderer)
                    with self.assertRaises(ValueError):
                        caps.studio_resolution(dict(aspect="custom",width=native[0],height=native[1],length=9),scope.renderer)


class CaptureTests(unittest.IsolatedAsyncioTestCase):
    async def test_checkpoint_before_complete_manifest_and_reject_wrong_checksum(self):
        import asyncio
        import base64
        import hashlib
        from scripts.phase24_2.capture import receive

        data = b"private-test-clip"
        digest = hashlib.sha256(data).hexdigest()
        payload = base64.b64encode(data).decode()
        def message(marker, body):
            return (marker + json.dumps(body) + "\n").encode()

        with tempfile.TemporaryDirectory() as work:
            folder = Path(work)
            stream = asyncio.StreamReader()
            done = asyncio.create_task(receive(stream, folder, 1))
            clip = {"number":1,"sha256":digest,"payload":payload}
            stream.feed_data(message("STUDIO_TAKE=",clip))
            await asyncio.sleep(0)
            self.assertEqual((folder/"clip-01.mp4").read_bytes(),data)
            final = {"artifacts":{"master.mp4":[digest,payload]}}
            stream.feed_data(message("CORESOME_QUALIFICATION_JSON=",final))
            stream.feed_eof()
            self.assertEqual(await done,final)
            self.assertEqual((folder/"review-copy.mp4").read_bytes(),data)
            for changed in ({"number":2},{"sha256":"0"*64}):
                stream = asyncio.StreamReader()
                stream.feed_data(message("STUDIO_TAKE=",{**clip,**changed}))
                stream.feed_eof()
                with self.assertRaises(ValueError):
                    await receive(stream, folder, 1)
            self.assertEqual((folder/"clip-01.mp4").read_bytes(),data)


class BudgetTests(unittest.TestCase):
    def test_interrupted_project_is_charged_once_and_requires_explicit_declaration(self):
        from scripts.phase24_2.reconcile import reconcile
        interval = dict(name="qual-phase242-film-rig3-5g-1", started_at=1, stopped_at=61,
                        instance_status="TERMINATED", owner="customer:phase2b2-qualification",
                        gpu_count=5, gpu_models=["NVIDIA GeForce RTX 5080"]*5, billable_seconds=60)
        with self.assertRaises(ValueError):
            reconcile([], [interval])
        result = reconcile([], [interval], incomplete=["phase242-film"])
        self.assertEqual(result["total_usd"], 0.0225)
        self.assertFalse(result["closed_intervals"][0]["evidence_retained"])
        for events in ([interval,interval], [{**interval,"owner":"someone-else"}],
                       [{**interval,"stopped_at":None}], [{**interval,"billable_seconds":72000}]):
            with self.assertRaises(ValueError):
                reconcile([], events, incomplete=["phase242-film"])


class MotionTests(unittest.TestCase):
    def test_matching_direction_and_blank_patch_rejection(self):
        try:
            import numpy as np
            from scripts.phase24_2.motion import patches
        except ModuleNotFoundError as error:
            if error.name not in ("numpy","av"):
                raise
            self.skipTest("Media review dependencies unavailable")
        texture = np.random.default_rng(42).uniform(0,255,(180,320)).astype(np.float32)
        self.assertEqual(patches(texture, np.roll(texture,(3,-2),(0,1)))["median_xy_px"],[-2.,3.])
        self.assertEqual(patches(np.zeros_like(texture),np.zeros_like(texture))["matched"],0)


class FilmPlanTests(unittest.TestCase):
    def test_three_reference_edit(self):
        import base64
        import time
        import uuid
        from unittest.mock import Mock
        from scripts.phase24_2 import film

        def request(path,body=None):
            if path=="api/meta":
                return dict(selected_model_id="model",creator_studio={"image_conditioning":True,"fps":24})
            if "upload" in path:
                return {"id":str(uuid.uuid4())}
            return body

        state = dict(MODEL="model",SHOTS=film.MASTER,FPS=24,GUIDE="",EXCLUDE=film.EXCLUDE,SEEDS=film.MASTER_SEEDS,
                     REFERENCES={i:"" for i in [0,4,7]},request=request, time=time,base64=base64,
                     Path=Path,uuid=uuid,original_surf=Mock(),PREFIX="api/creator/")
        exec(film.PROBE.split("peaks = {}")[0],state)
        scenes = state["project"]["scenes"]
        self.assertEqual(len(scenes), 10)
        self.assertEqual([s["seed"] for s in scenes[-3:]],[614275,521,523])
        self.assertTrue(all(film.GUIDE in s["visual_prompt"] for s in scenes[:7]))
        self.assertTrue(all(s["visual_prompt"] == film.CLOSING for s in scenes[7:]))
        self.assertEqual([i for i,s in enumerate(scenes) if "reference" in s],[0,4,7])
        self.assertTrue(all((s["reference_strategy"]=="upload")==("reference" in s) for s in scenes))
        self.assertEqual(sum(s["length"] for s in scenes),490)


class ManagedProbeTests(unittest.TestCase):
    def test_scoped_manifests_and_loopback(self):
        from scripts.phase24_2 import managed_5080 as managed

        for count in (5,6):
            script=ast.parse(managed.candidate(count))
            constants={node.targets[0].id:ast.literal_eval(node.value) for node in script.body
                       if isinstance(node,ast.Assign)}
            self.assertEqual(constants["COUNT"],count)
            self.assertEqual(constants["RENDERER"],caps.A14B_BLACKWELL[count])
            self.assertEqual(constants["AFTER"],(managed.AFTER if count==5 else managed.BOTH).encode())
            self.assertIn(f"A14B_BLACKWELL[{count}]",constants["SERVER"])
            self.assertNotIn("_application_config =",constants["SERVER"])
            self.assertIn("127.0.0.1:8901/",constants["CHECK"])
            self.assertNotIn("127.0.0.1:8899/",constants["CHECK"])
            self.assertIn("standard_121_rejected",constants["CHECK"])
            self.assertIn("hd_121_rejected",constants["CHECK"])
        for count in (1,4,7):
            with self.assertRaises(ValueError):
                managed.candidate(count)

    def test_isolated_queue_method_range(self):
        from scripts.phase24_2 import extension_targets
        methods=extension_targets.extension_methods().decode()
        source=ast.parse("class Candidate:\n"+methods).body[0]
        self.assertEqual([node.name for node in source.body],
                         ["_extension_plan","_extension_count","estimate_extension","extend"])
        self.assertNotIn("self.private =",methods)


class MountedImportsTests(unittest.TestCase):
    def test_explicit_mappings_do_not_flatten_the_separate_training_file_list(self):
        from scripts.phase22_3.release_agent import verify_mounted_imports

        with tempfile.TemporaryDirectory() as work:
            folder=Path(work)
            runtime=folder/"source"
            runtime.mkdir()
            (runtime/"workloads.py").write_text("""
class InstancesManager:
    def _prepare_runtime(self):
        for source_name, target_name in (("app.py","application_server.py"),("helper.py","helper.py")):
            pass
        for name in ("finetune_lora.py","training_dataset.py"):
            pass
""")
            (runtime/"app.py").write_text("assert __file__.endswith('application_server.py')")
            (runtime/"helper.py").write_text("VALUE=1")
            verify_mounted_imports(folder,runtime)
            self.assertEqual(sorted(p.name for p in (folder/"runtime").iterdir()),["application_server.py","helper.py"])
            (runtime/"helper.py").unlink()
            check=folder/"missing"
            check.mkdir()
            with self.assertRaises(FileNotFoundError):
                verify_mounted_imports(check,runtime)
