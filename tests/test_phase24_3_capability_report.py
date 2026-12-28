"""Guard the public capability report against same-GPU profile substitutions."""
import unittest

from coresome.inference_profiles import PROFILES
from scripts.phase24_2.catalog import MANAGED_CONFIGS, details


class ManagedCatalog(unittest.TestCase):
    def test_only_reviewed_configuration_reports_managed_access(self):
        self.assertEqual(MANAGED_CONFIGS.keys(), PROFILES.keys())
        for key, profile in PROFILES.items():
            with self.subTest(model=key):
                model = {"id": key, "template_id": "vllm-cuda", "limits": {}}
                config = {"id": MANAGED_CONFIGS[key] + ":offer",
                          "gpu_model": profile.gpu, "gpu_count": profile.gpu_count,
                          "template_id": profile.template_id}
                mode, bound, *_ = details(model, config)
                self.assertIn("Managed API", mode)
                self.assertIn(str(profile.context), bound)
                for change in ({"gpu_count": 8}, {"gpu_model": "different"}, {"template_id": "other"}):
                    with self.assertRaises(ValueError):
                        details(model, {**config, **change})
                other = config["id"].replace("-tp", "-pp").replace("-single", "-other")
                self.assertIn("Private inference", details(model, {**config, "id": other})[0])
