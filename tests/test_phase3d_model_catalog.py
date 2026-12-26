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
                      AND active = 1
                      AND qualification_state IN (
                          'internal-qualified', 'production-qualified'
                      )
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

    def test_qualified_creative_model_remains_visible_when_its_host_is_offline(self):
        host = self.fixture.infra.overview_data["hosts"][0]
        host["model_cache"] = {"entries": [{
            "cache_id": "wan2.2-ti2v-5b", "state": "ready", "revision": "5df3a4a3ed0628002308022198249dbbbd045d09",
        }]}
        def model():
            return next(item for item in self.fixture.service.public_models()["models"]
                        if item["id"] == "comfyui-video-wan22-ti2v-5b")

        self.assertTrue(model()["deployable"])
        host["status"] = "OFFLINE"
        offline = model()
        self.assertTrue(offline["compatible"])
        self.assertFalse(offline["deployable"])
        self.assertEqual(offline["compatibility_status"], "temporarily_unavailable")
        self.assertTrue(offline["configurations"])
        self.assertTrue(all(not row["available"] and not row["recommended"] for row in offline["configurations"]))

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

    def test_phase5s_security_images_replace_active_catalog_identities(self) -> None:
        expected = {
            "ubuntu-cuda": (
                "221446466acb3e403bc0b08b102a93840cb2880b57d91f81035141e340927c17",
                "d89109e1afa996291e4279b46cef9ce549c271ce8a1e24bb7b734b1b064e10ac",
            ),
            "pytorch-cuda": (
                "4e13bfe7565ab1b6190e16b5fe152071e4b96f86b2c5f6aba8e0fef6124bc0dd",
                "5b5225f8f40838b253edf3bb50c0b7d04f8343da3e890ac135459a5846d04d8d",
            ),
            "jupyterlab": (
                "641da03cbe1460880e85bc963139743cfa94b2b84515a7cc3fb83a0f58bf4802",
                "5bb547285841250d36ac58bc7f9b2ed8560f45e484750b8df00ee6b7fa34380a",
            ),
            "vllm-cuda": (
                "07895a895ce19d1124ac276b1ca2c0a3067da4fb4827b022811767feac0b8cdc",
                "8d71379a40d637e9d71ef7f0d1552784196d934ee3e3e2590885151aba4ce89e",
            ),
            "vllm-dp-cuda": (
                "07895a895ce19d1124ac276b1ca2c0a3067da4fb4827b022811767feac0b8cdc",
                "8d71379a40d637e9d71ef7f0d1552784196d934ee3e3e2590885151aba4ce89e",
            ),
            "vllm-multigpu-cuda": (
                "07895a895ce19d1124ac276b1ca2c0a3067da4fb4827b022811767feac0b8cdc",
                "8d71379a40d637e9d71ef7f0d1552784196d934ee3e3e2590885151aba4ce89e",
            ),
            "comfyui-image": (
                "04254f31e0b112fee70657a7d6c61667b112685893370ec7a1bda71454c2dfde",
                "672efa9395fb011f075ab4e92087bd9e69563eabf0ea8752360119b7b0c3b951",
            ),
            "comfyui-video": (
                "04254f31e0b112fee70657a7d6c61667b112685893370ec7a1bda71454c2dfde",
                "672efa9395fb011f075ab4e92087bd9e69563eabf0ea8752360119b7b0c3b951",
            ),
            "ollama": (
                "d1c83847cc5a1a53ae616cb6cc1d106d590bdc9a30376780eab2132afcaf17bf",
                "c18ea72a5b751081eb7d99a936e652f88ed00413ffc530a767866e2f3f2b5e45",
            ),
            "audio-transcribe": (
                "a36bab6341eed47f2c31bfe69c139721941f28c35b468ce6558cffb35b4e43e3",
                "bb19a0459d0576a501459a1913e8bdbdb9b49b21d61c525c96724eaf6684bd69",
            ),
            "pytorch-finetune": (
                "a355091411dacb45f1ada84689be0fdd9efb97f852199c1e194d5b696ac70040",
                "0c81c93f654fab9d4928edc9879624d3b5be7efa6173095ad3a76e41a70fe776",
            ),
            "jupyter-finetune": (
                "6501a755c30c85f00f85129ac9eb3e9fb73cda4329a0ca9e14825aa2e178be7f",
                "c27244e37869d2505fea8cef477b8e72869d99511367b7e4b926db90f8429a0a",
            ),
        }
        connection = self.fixture.service._connection()
        try:
            for template_id, (manifest, overlay) in expected.items():
                template = connection.execute(
                    "SELECT image, registry_digest, template_version FROM templates WHERE id = ?",
                    (template_id,),
                ).fetchone()
                self.assertIsNotNone(template, template_id)
                assert template is not None
                self.assertEqual(template["template_version"], "phase5s")
                self.assertEqual(template["registry_digest"], "sha256:" + manifest)
                self.assertTrue(str(template["image"]).endswith("@sha256:" + manifest))
                rules = connection.execute(
                    "SELECT host_id, image_digest, registry_digest, template_version, signature_required, sbom_required "
                    "FROM template_qualifications WHERE template_id = ? AND active = 1",
                    (template_id,),
                ).fetchall()
                self.assertTrue(rules, template_id)
                for rule in rules:
                    expected_local = overlay if rule["host_id"] in {"rig3", "rig4"} else manifest
                    self.assertEqual(rule["image_digest"], "sha256:" + expected_local)
                    self.assertEqual(rule["registry_digest"], "sha256:" + manifest)
                    self.assertEqual(rule["template_version"], "phase5s")
                    self.assertEqual(rule["signature_required"], 1)
                    self.assertEqual(rule["sbom_required"], 1)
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
