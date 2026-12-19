from __future__ import annotations

import unittest

from coresome.workloads import InstancesManager
from tests.test_commercial_platform import CommercialFixture


class Phase3DModelCatalogTests(unittest.TestCase):
    def setUp(self) -> None:
        self.fixture = CommercialFixture()

    def tearDown(self) -> None:
        self.fixture.close()

    def test_every_phase3d_configuration_has_an_exact_active_rule(self) -> None:
        connection = self.fixture.service._connection()
        try:
            rows = connection.execute(
                """
                SELECT c.*, t.active AS template_active,
                       t.qualification AS template_qualification
                FROM model_configurations c
                JOIN templates t ON t.id = c.template_id
                WHERE c.qualification_state = 'qualified'
                """
            ).fetchall()
            self.assertGreaterEqual(len(rows), 28)
            for row in rows:
                self.assertEqual(row["template_active"], 1)
                self.assertEqual(row["template_qualification"], "internal-qualified")
                rules = connection.execute(
                    """
                    SELECT id, require_same_numa
                    FROM template_qualifications
                    WHERE template_id = ? AND host_id = ? AND gpu_model = ?
                      AND active = 1 AND qualification_state = 'internal-qualified'
                      AND min_gpu_count <= ? AND max_gpu_count >= ?
                    """,
                    (
                        row["template_id"],
                        row["host_id"],
                        row["gpu_model"],
                        row["gpu_count"],
                        row["gpu_count"],
                    ),
                ).fetchall()
                self.assertTrue(rules, f"missing exact rule for {row['id']}")
                if row["template_id"] == "vllm-dp-cuda":
                    self.assertTrue(
                        all(rule["require_same_numa"] == 0 for rule in rules)
                    )
        finally:
            connection.close()

    def test_generic_vllm_keeps_same_numa_gate_on_rtx_5080_hosts(self) -> None:
        connection = self.fixture.service._connection()
        try:
            rules = connection.execute(
                """
                SELECT host_id, require_same_numa
                FROM template_qualifications
                WHERE template_id = 'vllm-cuda'
                  AND host_id IN ('rig3', 'rig4')
                  AND active = 1
                """
            ).fetchall()
            self.assertTrue(rules)
            self.assertTrue(all(row["require_same_numa"] == 1 for row in rules))
        finally:
            connection.close()

    def test_new_apps_are_listed_but_runtime_only_profiles_stay_hidden(self) -> None:
        apps = {item["id"]: item for item in self.fixture.service.public_apps()["apps"]}
        self.assertIn("audio-transcribe", apps)
        self.assertIn("pytorch-finetune", apps)
        self.assertIn("jupyter-finetune", apps)
        self.assertNotIn("vllm-dp-cuda", apps)
        self.assertNotIn("vllm-multigpu-cuda", apps)
        self.assertEqual(apps["audio-transcribe"]["category"], "audio")
        self.assertEqual(apps["pytorch-finetune"]["category"], "training")
        self.assertEqual(apps["jupyter-finetune"]["browser_mode"], "jupyter")

    def test_jupyter_finetune_enables_the_jupyter_workspace(self) -> None:
        for template_id in ("jupyterlab", "jupyter-finetune"):
            self.assertTrue(
                InstancesManager._jupyter_enabled(
                    {"template_qualification": {"template_id": template_id}}
                )
            )
        self.assertFalse(
            InstancesManager._jupyter_enabled(
                {"template_qualification": {"template_id": "pytorch-finetune"}}
            )
        )

    def test_phase3d_profiles_keep_signed_image_identities_separate(self) -> None:
        connection = self.fixture.service._connection()
        try:
            rows = connection.execute(
                """
                SELECT template_id, host_id, image_digest, registry_digest
                FROM template_qualifications
                WHERE template_id IN ('audio-transcribe', 'pytorch-finetune', 'jupyter-finetune')
                  AND active = 1
                """
            ).fetchall()
            self.assertTrue(rows)
            for row in rows:
                self.assertRegex(row["image_digest"] or "", r"^sha256:[0-9a-f]{64}$")
                self.assertRegex(row["registry_digest"] or "", r"^sha256:[0-9a-f]{64}$")
                if row["host_id"] in {"rig3", "rig4"}:
                    self.assertNotEqual(row["image_digest"], row["registry_digest"])
        finally:
            connection.close()

    def test_model_metadata_marks_all_configurations_as_shared_cache(self) -> None:
        connection = self.fixture.service._connection()
        try:
            models = connection.execute(
                """
                SELECT id, cache_id, qualification_state
                FROM model_catalog
                WHERE id IN (
                    'comfyui-image-flux2-klein-4b',
                    'comfyui-video-wan22-ti2v-5b',
                    'audio-faster-whisper-large-v3',
                    'vllm-qwen3-14b-awq',
                    'vllm-qwen3-32b-awq',
                    'vllm-qwen2.5-72b-instruct-awq',
                    'vllm-qwen3-coder-30b-a3b-fp8',
                    'finetune-qwen3-0.6b-pytorch',
                    'finetune-qwen3-0.6b-jupyter'
                )
                """
            ).fetchall()
            self.assertGreaterEqual(len(models), 9)
            for row in models:
                self.assertEqual(row["qualification_state"], "qualified")
                self.assertTrue(row["cache_id"])
        finally:
            connection.close()


if __name__ == "__main__":
    unittest.main()
