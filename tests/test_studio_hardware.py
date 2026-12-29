"""Release projection and admission must agree without widening legacy access."""

import unittest

from coresome import creator_capabilities as caps


class StudioHardwareTests(unittest.TestCase):
    def setUp(self):
        self.scopes = (*caps.ESSENTIAL_16, caps.ESSENTIAL_4090, *caps.PRO_WORKSPACES)
        self.policy = dict(
            release=caps.EDITOR_RELEASE,
            bundle=caps.EDITOR_RELEASE,
            allow_account_ids=["customer"],
            profiles=[
                dict(host=s.host, model=s.model_id, gpu_count=s.count)
                for s in self.scopes
            ],
        )
        self.config = {"creator_editor": self.policy}

    def contract(self, s):
        image = caps.AUDIO_IMAGES.get(s, s.registry_digest)
        return dict(
            template_id="comfyui-video",
            gpu_count=s.count,
            driver_min="580.178.04",
            driver_max_exclusive="581.0.0",
            signature_required=True,
            sbom_required=True,
            image_digest=image if s == caps.ESSENTIAL_4090 else s.image_id,
            registry_digest=image,
            gpu_model="NVIDIA GeForce " + s.gpu,
            cache_revisions=dict(s.caches),
        )

    def test_exact_five_packages_with_all_renderers_and_audio(self):
        seen = set()
        for s in caps.VIDEO_SCOPES:
            contract = self.contract(s)
            args = s.host, s.model_id, s.count, contract
            package = caps.studio_package(self.config, *args)
            if s not in self.scopes:
                self.assertIsNone(package)
                continue
            grant = caps.editor_contract(self.config, "customer", *args)
            self.assertTrue(caps.complete_studio_package(package, grant))
            row = caps.studio_comparison(package, False, True)
            self.assertTrue(row["music"] and row["effects"] and row["editor"])
            self.assertEqual(len(row["models"]), 3 if s.count > 1 else 1)
            self.assertTrue(any(m["image_conditioning"] for m in row["models"]))
            seen.add((row["tier"], s.gpu, s.count))
            for key in package[1]:
                incomplete = {
                    **grant,
                    "cache_revisions": {
                        k: v for k, v in grant["cache_revisions"].items() if k != key
                    },
                }
                self.assertFalse(caps.complete_studio_package(package, incomplete))
        self.assertEqual(
            seen,
            {
                ("Essential", "RTX 4080 SUPER", 1),
                ("Essential", "RTX 5080", 1),
                ("Essential", "RTX 4090", 1),
                ("Pro", "RTX 5080", 5),
                ("Pro", "RTX 4090", 4),
            },
        )

    def test_unentitled_comparison_cannot_grant_or_downgrade(self):
        for s in self.scopes:
            args = s.host, s.model_id, s.count, self.contract(s)
            package = caps.studio_package(self.config, *args)
            preview = caps.studio_comparison(package, True, False)
            self.assertNotIn("editor", preview)
            self.assertNotIn("weights", preview["models"][0])
            self.assertFalse(
                caps.complete_studio_package(
                    package, caps.editor_contract(self.config, "outsider", *args)
                )
            )
            self.assertFalse(caps.complete_studio_package(package, preview))
            self.assertNotIn("creator_editor", args[-1])

    def test_exact_pins_signature_profile_and_release(self):
        s = self.scopes[-1]
        args = self.config, s.host, s.model_id, s.count
        c = self.contract(s)
        for override in (
            dict(signature_required=False),
            dict(sbom_required=False),
            dict(registry_digest="old"),
            dict(gpu_count=6),
            dict(gpu_model="other"),
            dict(cache_revisions={}),
            dict(
                cache_revisions={
                    **c["cache_revisions"],
                    caps.MUSIC_RELEASES[s][0]: "old",
                }
            ),
        ):
            self.assertIsNone(caps.studio_package(*args, {**c, **override}))
        for key in ("profiles", "bundle", "release"):
            prev = self.policy.pop(key)
            self.assertIsNone(caps.studio_package(*args, c))
            self.policy[key] = prev

    def test_thermal_hold_preserves_comparison_only(self):
        from commercial.service import CommercialService

        gpu = dict(
            commercial_qualified=False,
            thermal={"blocked": True},
            state="MINING",
            health_status="ok",
            operator_quarantine=False,
        )
        self.assertTrue(CommercialService._studio_display_gpu(gpu))
        self.assertFalse(CommercialService._offer_gpu_available(gpu))
        self.assertFalse(
            CommercialService._studio_display_gpu({**gpu, "operator_quarantine": True})
        )
        self.assertFalse(
            CommercialService._studio_display_gpu({**gpu, "thermal": None})
        )

    def test_owner_gate_changes_only_the_verified_account(self):
        import json
        from scripts.phase25_3.studio_audit import owner_settings

        self.policy["allow_account_ids"] = ["a", "b"]
        self.config["creator_portability"] = {"allow_account_ids": ["a", "b"]}
        raw = json.dumps(self.config)
        result = json.loads(owner_settings(raw, "owner", ["a", "b"]))
        self.assertEqual(
            result["creator_editor"].pop("allow_account_ids"), ["a", "b", "owner"]
        )
        self.policy.pop("allow_account_ids")
        self.assertEqual(result, self.config)
        with self.assertRaises(RuntimeError):
            owner_settings(raw, "owner", ["a", "other"])


class AvailabilityCopy(unittest.TestCase):
    def reason(self, *boards, available=2, cache=True, code="", **host):
        from commercial.service import CommercialService

        return CommercialService._studio_hardware_reason(
            dict(host_id="test", gpu_model="A", gpu_count=4),
            {"status": "ONLINE", **host},
            {"gpus": [{"host_id": "test", "model": "A", **b} for b in boards]},
            available, cache, code,
        )

    def test_safety_copy_requires_an_actual_constraining_hold(self):
        reduced = dict(thermal=dict(status="protecting", blocked=False, cap=240))
        check = dict(thermal=dict(status="protecting", blocked=True, reason="private"))
        for status, text in (
            ("protecting", "Cooling checks"),
            ("inspection", "Hardware inspection"),
            ("critical", "Hardware inspection"),
            ("unavailable", "fresh safety check"),
        ):
            hold = dict(thermal=dict(status=status, blocked=True, reason="private"))
            result = self.reason(reduced, reduced, hold, hold, hold)
            self.assertIn("2 of 4 GPUs available", result)
            self.assertIn(text, result)
            self.assertNotIn("private", result)
        self.assertIn("in use", self.reason(reduced, reduced, dict(instance_id="private"),
                                            dict(state="RESERVED"), check))
        self.assertIn("in use", self.reason(reduced, dict(instance_id="private"),
                                           dict(check, host_id="other"), dict(check, model="B")))
        self.assertNotIn("Cooling", self.reason(reduced, reduced))

    def test_matching_capacity_does_not_override_other_gates(self):
        self.assertIn("models", self.reason(available=5, cache=False))
        self.assertIn("memory", self.reason(available=4, code="RESOURCE_UNAVAILABLE"))
        self.assertIn("group", self.reason(available=4, code="GPU_TOPOLOGY_UNQUALIFIED"))
        self.assertIn("maintenance", self.reason(scheduling_enabled=False))
        self.assertIn("hardware check", self.reason(status="OFFLINE"))
