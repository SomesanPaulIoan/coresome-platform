import hashlib
import json
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

from coresome.training_studio import TrainingStudio


class TrainingResumeTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.studio = TrainingStudio(tmp.name, "trainer.py")
        self.run_id = "a" * 32
        self.root = self.studio._path(self.run_id)
        self.output = self.root / "output"
        self.output.mkdir(parents=True)
        self.checkpoint(40)
        data = b"synthetic QA record"
        (self.root / "test.jsonl").write_bytes(data)
        self.run = dict(id=self.run_id, state="completed", options={"steps": 40},
                        dataset="test.jsonl", dataset_sha256=hashlib.sha256(data).hexdigest())
        self.save()

    def save(self):
        (self.root / "run.json").write_text(json.dumps(self.run))

    def checkpoint(self, step):
        path = self.output / f"checkpoint-{step}"
        path.mkdir()
        (path / "trainer_state.json").write_text(json.dumps({"global_step": step}))
        (path / "adapter_model.safetensors").write_bytes(b"fixture")

    def test_completed_requires_a_larger_budget_without_starting_a_worker(self):
        with patch.object(self.studio, "_launch") as launch:
            with self.assertRaisesRegex(ValueError, "41"):
                self.studio.resume(self.run_id, {"steps": 40})
            launch.assert_not_called()
            self.assertEqual(self.studio.resume(self.run_id, {"steps": 41})["options"]["steps"], 41)
            launch.assert_called_once()

    def test_interruption_mid_run_preserves_budget_but_final_checkpoint_blocks_replay(self):
        self.run.update(state="interrupted", options={"steps": 100})
        self.save()
        with patch.object(self.studio, "_launch") as launch:
            self.studio.resume(self.run_id, {"steps": 100})
            launch.assert_called_once()
            self.checkpoint(100)
            with self.assertRaisesRegex(ValueError, "101"):
                self.studio.resume(self.run_id, {"steps": 100})
            self.checkpoint(200)
            with self.assertRaisesRegex(ValueError, "limit"):
                self.studio.resume(self.run_id, {"steps": 200})
            launch.assert_called_once()

    def test_old_attempt_progress_is_not_displayed_during_restart(self):
        progress = self.output / "training-progress.json"
        progress.write_text('{"step": 40, "planned_steps": 40}')
        self.run.update(state="running", started_at=time.time() + 1)
        self.save()
        self.assertNotIn("progress", self.studio.detail(self.run_id))
        self.run["started_at"] -= 2
        self.save()
        self.assertEqual(self.studio.detail(self.run_id)["progress"]["step"], 40)
