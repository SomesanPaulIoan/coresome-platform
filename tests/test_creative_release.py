"""Image Pro must never turn an arbitrary offer, expired pilot or public view into a deployment."""

import copy
import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from coresome import creator_capabilities as cap
from scripts.creative_release import accept, catalog, release, verify


class ReleaseTests(unittest.TestCase):
    def setUp(self):
        self.original = {
            "release": cap.IMAGE_RELEASE,
            "signed_projects": True,
            "features": list(release.FEATURES),
            "devices": sorted({g for h, g in cap.IMAGE_DEVICES}),
            "profiles": [
                {"host": h, "model": cap.IMAGE_PRIMARY, "gpu_count": 1}
                for h, g in cap.IMAGE_DEVICES
            ],
            "qualified": copy.deepcopy(release.ROWS),
            "allow_account_ids": ["existing"],
        }

    def grant(
        self, policy, account, key=catalog.PRO, host="rig2", gpu=catalog.GPU, count=1
    ):
        contract = {
            "template_id": "comfyui-image",
            "gpu_model": gpu,
            "gpu_count": count,
            "template_version": "phase5s",
            "cuda_version": "12.8",
            "driver_min": "580.178.04",
            "driver_max_exclusive": "581.0.0",
            "signature_required": True,
            "sbom_required": True,
            "registry_digest": cap.WAN_IMAGE,
            "image_digest": cap.IMAGE_DEVICES[host, gpu],
            "cache_revisions": {catalog.CACHE: cap.IMAGE_PINS[catalog.CACHE]},
        }
        return cap.image_contract(
            {"image_studio": policy, "creator_portability": {"enabled": True}},
            account,
            host,
            cap.IMAGE_PRIMARY,
            count,
            contract,
            configuration_id=key,
        )

    def test_expiring_pilot_preserves_existing_profiles(self):
        before = copy.deepcopy(self.original)
        qa = release.policy(self.original, ["one", "two"], 300)
        with patch("time.time", return_value=299):
            self.assertIn("image_pro_configuration", self.grant(qa, "one"))
            self.assertNotIn("image_studio", self.grant(qa, "existing"))
            self.assertNotIn("image_studio", self.grant(qa, "other"))
        with patch("time.time", return_value=300):
            self.assertNotIn("image_studio", self.grant(qa, "one"))
            self.assertIn("image_studio", self.grant(qa, "existing", catalog.SOURCE))
        self.assertEqual(self.original, before)

    def test_production_no_static_account_list_dependency(self):
        policy = release.policy(self.original)
        for account in ("new", "existing"):
            grant = self.grant(policy, account)
            self.assertEqual(grant["image_pro_configuration"], catalog.PRO)
            self.assertTrue(
                set(release.EXTRA + ["portable"]) <= set(grant["image_features"])
            )
            self.assertEqual(
                grant["cache_revisions"],
                {name: item["revision"] for name, item in verify.manifests().items()},
            )
            for host, gpu in cap.IMAGE_DEVICES:
                self.assertEqual(
                    self.grant(policy, account, catalog.SOURCE, host, gpu),
                    self.grant(self.original, "existing", catalog.SOURCE, host, gpu),
                )
        for grant in (
            self.grant(policy, None),
            self.grant(policy, "new", count=2),
            self.grant(policy, "new", host="rig3", gpu="NVIDIA GeForce RTX 5080"),
            self.grant(policy, "new", key=catalog.PRO + "x"),
        ):
            self.assertNotIn("image_studio", grant)

    def test_closed_on_scope_drift(self):
        with self.assertRaises(AssertionError):
            release.policy(dict(self.original, temporary=[]))
        with self.assertRaises(AssertionError):
            release.policy(self.original, ["one", "existing"], 300)

    def test_browser_evidence_binds_each_original_and_its_dimensions(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            frame = root / "frame-1.png"
            header = (
                b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR" + (1024).to_bytes(4, "big") * 2
            )
            data = header + b"test"
            frame.write_bytes(data)
            job = {
                "width": 1024,
                "height": 1024,
                "seconds": 10,
                "sha256": hashlib.sha256(data).hexdigest(),
            }
            receipt = {"errors": [], "operations": [job]}
            path = root / "receipt.json"
            path.write_text(json.dumps(receipt))
            self.assertEqual(accept.rendered(root), receipt)
            for change in (
                {"type": "replay"},
                {"errors": ["Error"]},
                {"operations": []},
                {"operations": [dict(job, height=2048)]},
            ):
                path.write_text(json.dumps({**receipt, **change}))
                with self.assertRaises(AssertionError):
                    accept.rendered(root)
            path.write_text(json.dumps(receipt))
            frame.write_bytes(header + b"changed")
            with self.assertRaises(AssertionError):
                accept.rendered(root)

    def test_catalog_proof_and_rollback(self):
        for enable in (True, False):
            sql = catalog.transaction(enable, dry=True)
            self.assertIn(catalog.PRO, sql)
            self.assertIn(cap.IMAGE_PRO_CACHE[1], sql)
            self.assertTrue(sql.endswith("ROLLBACK;"))
            self.assertNotIn("DELETE ", sql)
            self.assertNotIn("pricing", sql)

    def test_existing_balance_guard_keeps_storage_then_stops_compute(self):
        # A local commercial database and a synthetic clock interval keep real wallets untouched.
        from tests import test_commercial_platform as lab

        helper = lab.CommercialPlatformTests()
        helper.setUp()
        self.addCleanup(helper.tearDown)
        f = helper.f
        helper._deploy(
            f.customer_auth, helper._offer(), helper._add_key(f.customer_auth)
        )
        instance = next(iter(f.infra.instances))
        f.infra.make_ready(instance, gpu_seconds=120)
        f.service.background_tick()
        self.assertEqual(f.infra.instances[instance]["status"], "READY")
        f.infra.make_ready(instance, gpu_seconds=10_000_000)
        f.service.background_tick()
        self.assertEqual(f.infra.instances[instance]["status"], "STOPPING")
        f.service.background_tick()
        self.assertEqual(
            [x for x in f.infra.calls if x[0] == "transition"],
            [("transition", instance, "stop")],
        )

    def test_policy_change_preserves_only_independent_qualification(self):
        placement = {"active_instances": 1, "gpu_claims": 2, "claims_sha256": "a" * 64}
        row = [
            "rig3",
            "READY",
            2,
            "video30parity-rig3-012345abcdef",
            True,
            2,
            "comfyui-video-wan22-ti2v-5b",
        ]
        self.assertEqual(release.review_placement(placement, [row], 0), "a" * 64)
        for n, bad in enumerate(
            ["rig2", "PROVISIONING", 1, "customer-name", False, 1, "other"]
        ):
            with self.subTest(field=n), self.assertRaises(AssertionError):
                release.review_placement(placement, [row[:n] + [bad] + row[n + 1 :]], 0)
        for shape, rows, customers in [
            (placement, [row], 1),
            (placement, [row, row], 0),
            (dict(placement, gpu_claims=3), [row], 0),
        ]:
            with self.assertRaises((ValueError, AssertionError)):
                release.review_placement(shape, rows, customers)
        with patch.object(release, "independent_qualification", return_value="a" * 64):
            release.release_window("promote", "a" * 64)
            for op, checksum in [
                ("deploy", "a" * 64),
                ("rollback", "a" * 64),
                ("promote", "b" * 64),
            ]:
                with self.assertRaises(AssertionError):
                    release.release_window(op, checksum)
        with patch.object(release, "idle") as check:
            release.release_window("promote", None)
            check.assert_called_once_with()
