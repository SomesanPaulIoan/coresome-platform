"""Customer display identity is a projection of the saved rental, never a new grant."""
import json
from pathlib import Path
import unittest
from unittest.mock import patch
import uuid

from commercial.service import _saved_product
from commercial.transactional_email import render_template
from coresome import creator_capabilities as caps
from scripts.phase28_1.catalog import build_rows
from tests import test_commercial_platform as lab


class StudioIdentity(unittest.TestCase):
    def test_existing_rentals(self):
        def product(template="comfyui-image", contract=None, model=None):
            return _saved_product(dict(template_id=template, qualification_json=json.dumps(contract or {}),
                model_snapshot_json=json.dumps(model or {}), model_id=(model or {}).get("id"),
                host_id="rig2", name="Coresome Image Studio"))["id"]

        flux = {"id": caps.IMAGE_PRIMARY, "name": "FLUX.2 Klein 4B FP8"}
        self.assertEqual(product(model=flux), "comfyui")
        for version in ("image-28.1", "image-28.2"):
            self.assertEqual(product(contract={"image_studio": version}, model=flux), "image-studio")
            self.assertEqual(product(model={**flux, "configuration": {"image_studio": version}}), "image-studio")

        wan = {"id": caps.WAN_SCOPE}
        self.assertEqual(product("comfyui-video", model=wan), "comfyui")
        self.assertEqual(product("comfyui-video", {"creator_editor": caps.EDITOR_RELEASE}), "creator-studio")
        for model in ({"limits":{"creator_studio": True}}, {"configuration":{"limits":{"creator_studio": True}}}):
            self.assertEqual(product("comfyui-video", model=model), "creator-studio")
        scope = next(s for s in caps.VIDEO_SCOPES if s.model_id == caps.WAN_SCOPE and s.host == "rig2")
        legacy = dict(template_id="comfyui-video", gpu_count=scope.count, gpu_model=lab.MODEL,
                      signature_required=True, sbom_required=True, image_digest=scope.image_id,
                      registry_digest=scope.registry_digest, cache_revisions=dict(scope.caches))
        self.assertEqual(product("comfyui-video", legacy, wan), "creator-studio")
        for changes in (dict(gpu_count=2), dict(image_digest="different"), dict(cache_revisions={})):
            self.assertEqual(product("comfyui-video", {**legacy, **changes}, wan), "comfyui")
        self.assertIsNone(_saved_product({"template_id":"pytorch-cuda"}))

    def test_new_rentals(self):
        for kind in ("image", "video", "standalone"):
            with self.subTest(kind=kind):
                self.new_rental(kind)

    def new_rental(self, kind):
        test = lab.CommercialPlatformTests()
        test.setUp()
        self.addCleanup(test.tearDown)
        fixture = test.f
        service, auth = fixture.service, fixture.customer_auth
        db = service._connection()
        self.addCleanup(db.close)
        extra = {}
        if kind == "image":
            mid, template, pins = caps.IMAGE_PRIMARY, "comfyui-image", caps.IMAGE_PINS
            cid, inserts, _ = build_rows(Path(__file__).resolve().parents[1], "rig2")
            for statement in inserts:
                db.execute(statement)
            db.execute("UPDATE model_configurations SET active=1 WHERE id=?", (cid,))
            db.execute("UPDATE model_runtime_qualifications SET active=1 WHERE configuration_id=?", (cid,))
            service.config["image_studio"] = dict(
                release=caps.IMAGE_RELEASE, allow_account_ids=[auth["user"]["id"]], devices=[lab.MODEL],
                profiles=[dict(host="rig2", model=mid, gpu_count=1)], qualified={"rig2/"+lab.MODEL:[]}, features=[],
            )
            extra.update(image_studio_release=caps.IMAGE_RELEASE, sdxl_terms="openrail++-m-2023-07-26")
            product, launch = "Coresome Image Studio", "Open Image Studio"
        else:
            mid, template, pins = caps.WAN_SCOPE, "comfyui-video", dict([caps.WAN_CACHE])
            cid = "mc-phase3d-comfyui-video-wan22-ti2v-5b-rig2-4090-single"
            product, launch = "ComfyUI", "Open ComfyUI"
            if kind == "video":
                db.execute("UPDATE model_configurations SET limits_json=json_set(limits_json,"
                           "'$.creator_studio',json('true')) WHERE id=?", (cid,))
                product, launch = "Coresome Creator Studio", "Open Creator Studio"
        db.commit()
        fixture.infra.overview_data["hosts"][0]["model_cache"] = {
            "entries": [dict(cache_id=k, revision=v, state="ready") for k,v in pins.items()]
        }
        offer, key = test._offer(), test._add_key(auth)
        quote = service.pricing_quote(offer["id"], template, gpu_count=1, storage_gb=120, model_configuration_id=cid)
        payload = dict(name="comfyui-proof", template_id=template, model_configuration_id=cid, model_id=mid,
                       offer_id=offer["id"], gpu_count=1, storage_gb=120, ssh_key_id=key["id"], env={},
                       expected_policy_version=quote["policy_version"], expected_pricing_version=quote["pricing_version"],
                       expected_hourly_usd=quote["totals"]["per_hour_usd"], expected_quote_id=quote["quote_id"], **extra)
        with patch.object(service.transactional_email, "queue_account_email", return_value=True) as send:
            created = service.deploy_instance(auth, payload, idempotency_key=str(uuid.uuid4()))
            self.assertEqual(created["status"], "PROVISIONING")
            self.assertFalse(created["workspace"]["application"]["available"])
            self.assertEqual(created["application_product"]["name"], product)
            fixture.infra.make_ready(next(iter(fixture.infra.instances)), gpu_seconds=3600)
            service.config.pop("image_studio", None)
            ready = service.instance_detail(auth, created["id"])
            self.assertEqual(ready["workspace"]["application"]["action_label"], launch)
            self.assertEqual(ready["workspace"]["application"]["name"], product)
            self.assertTrue(ready["workspace"]["application"]["available"])
            self.assertEqual(ready["selected_model"]["id"], mid)
            self.assertEqual(ready["template_id"], template)
            calls = {call.kwargs["template"]:call.kwargs["variables"] for call in send.call_args_list}
            for event in ("deployment_confirmed", "deployment_ready"):
                self.assertEqual(calls[event]["application_name"], product)
                rendered = render_template(event, calls[event], base_url="https://studio.test")
                self.assertIn(product, rendered.text)
            summary = service.billing_summary(auth)
            self.assertEqual(summary["usage"][0]["application_name"], product)
            self.assertEqual(service.instance_detail(auth,created["id"])["recorded_compute_seconds"], 3600)
            self.assertAlmostEqual(service.instance_detail(auth, created["id"])["estimated_cost_usd"],
                                   sum(row["cost_usd"] for row in summary["usage"]), places=5)
            stopped = service.stop_instance(auth, created["id"])
            self.assertEqual(stopped["application_product"]["name"], product)
            self.assertFalse(stopped["workspace"]["tools"]["application"])
