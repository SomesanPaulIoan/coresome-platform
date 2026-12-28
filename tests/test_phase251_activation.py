"""Exercise the release gate without a production account, network or filesystem writes."""
from copy import deepcopy
import unittest
from unittest.mock import patch

from commercial.service import _portable_project_contract
from coresome import creator_capabilities as caps
from scripts.phase25_1 import activate_editor as release


class RestrictedRelease(unittest.TestCase):
    def setUp(self):
        self.ids = ["approved-a", "approved-b"]
        with patch.object(release.commercial, "psql", return_value='["test-a", "test-b"]'):
            self.qa = release.qa_policy()
        self.config = {
            k: dict(enabled=True, allow_account_ids=list(self.ids), profiles=self.qa["profiles"])
            for k in ("creator_portability", "inference_api")
        }
        self.edge = deepcopy(self.config)

    def policy(self):
        return release.restricted_policy(self.config, self.edge, self.ids, self.qa)

    def test_exact_cohort_and_roles(self):
        result = self.policy()
        self.assertNotIn("acceptance", result)
        self.assertEqual(self.ids, result["allow_account_ids"])
        self.assertEqual(result["bundle"], caps.EDITOR_RELEASE)
        for settings in (self.config, self.edge):
            for feature in settings:
                for drift in [dict(enabled=False), dict(allow_account_ids=["approved-a", "someone"]),
                              dict(allow_account_ids=["*"]), dict(allow_account_ids=self.ids * 2)]:
                    with patch.dict(settings[feature], drift), self.assertRaises(RuntimeError):
                        self.policy()
        for accounts in [["test-a", "approved-a"], self.ids * 2, ["test-b"], ["approved-a"] * 2, None]:
            with self.assertRaises(RuntimeError):
                release.restricted_policy(self.config, self.edge, accounts, self.qa)
        self.qa["profiles"][0]["gpu_count"] = 6
        with self.assertRaises(RuntimeError):
            self.policy()

    def test_signed_bundle_with_portability(self):
        cfg = {**self.config, "creator_editor": self.policy()}
        for s in (*caps.PRO_WORKSPACES, caps.ESSENTIAL_4090):
            essential = s == caps.ESSENTIAL_4090
            contract = dict(template_id="comfyui-video", gpu_count=s.count, driver_min="580.178.04",
                            driver_max_exclusive="581.0.0", signature_required=True, sbom_required=True,
                            image_digest=caps.VOICE_IMAGE if essential else s.image_id,
                            registry_digest=caps.VOICE_IMAGE if essential else s.registry_digest,
                            gpu_model="NVIDIA GeForce "+s.gpu, cache_revisions=dict(s.caches))
            for account in [*self.ids, "test-a", "test-b", "stranger", None]:
                args = (cfg, account, s.host, s.model_id, s.count)
                portable = _portable_project_contract(*args, contract)
                grant = caps.editor_contract(*args, portable)
                if account not in self.ids:
                    self.assertEqual(grant, contract)
                    continue
                spec = dict(template_qualification=grant, model_id=s.model_id, image_id=contract["image_digest"],
                            gpu_uuids=list(range(s.count)), memory_mb=s.memory_mb, vcpus=s.vcpus,
                            model_cache_mounts=[dict(cache_id=k, revision=v) for k,v in grant["cache_revisions"].items()])
                runtime = caps.runtime_config(s.host, spec)
                self.assertEqual(runtime["creator_editor"], caps.EDITOR_RELEASE)
                self.assertTrue(runtime["creator_music"] and runtime["creator_effects"] and runtime["creator_portability"])
                self.assertEqual(len(caps.workspace_models(s.renderer, runtime)), 1 if essential else 3)
                view = caps.catalog_workspace(s.host, contract["gpu_model"], s.count, s.model_id,
                                              grant["cache_revisions"], True, grant=grant)
                self.assertTrue(view["music"] and view["effects"])
                self.assertEqual([m["id"] for m in view["models"]], list(caps.workspace_models(s.renderer, runtime)))

    def test_release_requires_all_real_browser_evidence(self):
        import json
        from pathlib import Path
        import tempfile
        good = dict(recovered_identical=True, signed=True, launches=1, final_state="TERMINATED",
                    open_usage_usd=0, editor=caps.EDITOR_RELEASE, ready_intervals=2, verified_1080p=True,
                    validated_library=True, duration=32, narration_with_captions=False,
                    cancellation=None, media_drop_and_clip_edits=False, mixer_controls=False)
        cases = [dict(good, count=4), dict(good, count=5), dict(good, count=1, narration_with_captions=True,
                 voices=["en","es","ro","de","fr"], jobs=[{"file":f} for f in ("alternate-score.wav","alternate-surf.wav")]),
                 dict(good, count=4, validated_library=False, cancellation={"elapsed":10}, media_drop_and_clip_edits=True,
                      mixer_controls=True)]
        fleet = dict(gpu_claims=0, orphan_claims=0, open_test_usage_intervals=0,
                     test_storage_allocations_not_released=0, overlapping_test_usage_intervals=0)
        with tempfile.TemporaryDirectory() as tmp, patch.object(release,"EVIDENCE",Path(tmp)):
            data = Path(tmp)/"production-browser.json"
            health = Path(tmp)/"recovered.json"
            health.write_text(json.dumps(fleet))
            data.write_text(json.dumps(cases))
            release.check_trials()
            for item,field in [(0,"signed"),(0,"duration"),(1,"recovered_identical"),(2,"narration_with_captions"),
                               (3,"cancellation"),(3,"mixer_controls")]:
                with patch.dict(cases[item],{field:False}):
                    data.write_text(json.dumps(cases))
                    with self.assertRaises(RuntimeError):
                        release.check_trials()
            data.write_text(json.dumps(cases))
            health.write_text(json.dumps({**fleet,"orphan_claims":1}))
            with self.assertRaises(RuntimeError):
                release.check_trials()
