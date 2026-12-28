"""Acceptance regressions for workspace history, status and exact video candidates."""
import ast
import json
import math
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from coresome import application_server as app
from scripts.phase24_3.native import candidate, SCOPES


class PlaygroundLibrary(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        root = Path(directory.name)
        workspace = patch.object(app, "WORKSPACE", root)
        workspace.start()
        self.addCleanup(workspace.stop)
        self.file = root / app.CHAT_HISTORY_FILE
        self.model = "qwen2.5:0.5b"
        self.original = [{"role": "user", "content": "First"}, {"role": "assistant", "content": "Answer"}]
        self.file.write_text(json.dumps({self.model: self.original, "other": []}))

    def view(self):
        return app._chat_view(app._chat_book(app._playground_history(), self.model))

    def change(self, action, **kwargs):
        return app._chat_mutation(self.model, dict(action=action, version=self.view()["version"], **kwargs))

    def test_create_resume_rename_and_delete_only_the_selected_chat(self):
        self.assertEqual(self.view()["messages"], self.original)
        second = self.change("create", name="Trip")
        self.assertFalse(second["messages"])
        app._remember_playground({"model": self.model, "messages": self.original[:1]}, "Second", second["version"])
        self.assertEqual(self.change("rename", name="Beach")["messages"][-1]["content"], "Second")
        self.assertEqual(self.change("open", id="main")["messages"], self.original)
        self.assertEqual(self.change("open", id=second["active"])["chats"][-1]["name"], "Beach")
        restored = self.change("delete", id=second["active"])
        self.assertEqual(restored["messages"], self.original)
        self.assertEqual(app._playground_history()["other"], [])
        self.assertEqual(self.file.stat().st_mode & 0o077, 0)
        self.assertEqual(self.change("delete", id="main")["messages"], [])

    def test_reject_stale_events_and_concurrent_changes(self):
        old = self.view()
        self.change("create", name="Trip")
        before = self.file.read_bytes()
        with self.assertRaises(app.CreatorConflict):
            app._chat_mutation(self.model, dict(action="rename", version=old["version"], name="Old"))
        with self.assertRaises(ValueError):
            app._remember_playground({"model":self.model, "messages":[]}, "late", old["version"])
        with patch.dict(app.ACTIVE_CHAT, session={}):
            with self.assertRaises(app.CreatorConflict):
                self.change("delete", id=self.view()["active"])
        for bad in [{"name":"trip"}, {"name":"\t"}, {"name":"x"*65}]:
            with self.assertRaises(ValueError):
                self.change("create", **bad)
        with self.assertRaises(ValueError):
            self.change("open", id="unknown")
        self.assertEqual(self.file.read_bytes(), before)

    def test_storage_and_invalid_history_never_erase_original(self):
        initial = self.file.read_bytes()
        with patch.object(app.shutil, "disk_usage", return_value=SimpleNamespace(free=200, total=1000)):
            with self.assertRaises(ValueError):
                self.change("create", name="Overflow")
        self.assertEqual(self.file.read_bytes(), initial)
        self.file.write_text("{")
        with self.assertRaises(ValueError):
            self.view()
        self.assertEqual(self.file.read_text(), "{")
        original = self.file.with_suffix(".original")
        self.file.rename(original)
        self.file.symlink_to(original)
        with self.assertRaises(ValueError):
            self.view()
        self.assertEqual(original.read_text(), "{")


class TrainingProgress(unittest.TestCase):
    def test_training_callback_uses_observed_steps(self):
        # Exercise the callback without importing torch or requiring a GPU.
        code = ast.parse(Path("examples/finetune_lora.py").read_text())
        callback = next(n for n in code.body if isinstance(n, ast.ClassDef) and n.name == "JobStatus")
        reports = []
        context = dict(TrainerCallback=object, math=math, write_json=lambda _, data: reports.append(data))
        exec(compile(ast.Module(body=[callback], type_ignores=[]), "JobStatus", "exec"), context)
        status = context["JobStatus"](None)
        status.stage("loading")
        self.assertNotIn("step", reports[-1])
        state = SimpleNamespace(global_step=2, max_steps=12, epoch=0.1)
        control = SimpleNamespace(should_evaluate=False, should_save=False)
        status.on_log(None, state, control, {"loss":1.5, "invalid":float("inf")})
        self.assertEqual(reports[-1]["metrics"], {"loss":1.5})
        status.stop = True
        status.on_step_end(None, state, control)
        self.assertTrue(control.should_save and control.should_training_stop)
        self.assertEqual(reports[-1]["stage"], "checkpoint")
        status.on_save(None, state, control)
        self.assertEqual(reports[-1]["stage"], "checkpoint_saved")
        self.assertEqual(reports[-1]["step"], 2)


class NativeCandidate(unittest.TestCase):
    def test_campaign_never_guesses_an_unmeasured_scope(self):
        for name in ("t2v-4090-4", "t2v-5080-5", "t2v-5080-6"):
            scope = SCOPES[name]
            script = candidate(scope, 161)
            self.assertIn("FRAMES=161", script)
            self.assertIn("NATIVE=(672, 384)" if scope.count == 4 else "NATIVE=(608, 352)", script)
            with self.assertRaises(ValueError):
                candidate(scope, 160)


class CampaignAccounting(unittest.TestCase):
    def test_only_dedicated_closed_usage_is_included(self):
        from scripts.phase24_3.ledger import reconcile
        trial = dict(name="qual-phase243-native193-rig2-4g-1", owner="customer:phase2b2-qualification",
                     gpu_count=4, billable_seconds=900, stopped_at=1200, instance_status="TERMINATED")
        report = reconcile([{"name":"unrelated"}, trial], final=True)
        self.assertEqual((report["total"],report["remaining"]), (.35,21.635417))
        for change in (dict(owner="unexpected"),dict(gpu_count=1),dict(billable_seconds=-1)):
            with self.assertRaises(ValueError):
                reconcile([{**trial,**change}])
        for change in (dict(stopped_at=None),dict(instance_status="STOPPED"),dict(billable_seconds=90000)):
            with self.assertRaises(RuntimeError):
                reconcile([{**trial,**change}],final=True)


class PublicEvidence(unittest.TestCase):
    def test_isolated_native_probe_never_changes_public_selector(self):
        from coresome import creator_capabilities as caps
        for scope_name, length, size in (("t2v-4090-4", 321, (512,288)),
                                         ("t2v-5080-6", 241, (512,288))):
            scope = SCOPES[scope_name]
            initial = caps.studio_controls(scope.renderer, storyboard=True, voices=[])
            program = candidate(scope, length)
            self.assertIn(f"NATIVE={size!r}", program)
            self.assertEqual(initial, caps.studio_controls(scope.renderer, storyboard=True, voices=[]))
            rows = {tuple(row["size"]): row["frames"] for row in initial["native_sizes"]}
            self.assertNotIn(length, rows.get(size, []))
            self.assertEqual(list(rows.get((1280,720), [])), [49] if scope.count == 4 else [])
        with self.assertRaises(ValueError):
            candidate(SCOPES["t2v-5080-5"], 321)

    def test_generation_equivalent_is_not_hourly_or_warm_cost(self):
        from scripts.phase24_3.catalog import measurement, report
        row = dict(hourly_usd=1.4, verified_performance=dict(
            frames=49, generation_seconds=226.708, warm_generation_seconds=10))
        self.assertIn("USD 0.088164 generation", measurement(row))
        self.assertEqual(measurement(dict(verified_performance={})), "No result published")
        with self.assertRaises(ValueError):
            report({"generated_at":"first"}, {"catalog_at":"second"})
