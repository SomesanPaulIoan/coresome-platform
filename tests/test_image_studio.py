"""Image Studio contracts, durable media, queue and account-bound transfer."""
import io
import os
from pathlib import Path
import shutil
import tempfile
import threading
import unittest
from unittest.mock import patch
import uuid
import zipfile

from PIL import Image

from coresome import application_server as app, creator_capabilities as caps, image_studio as studio
from gateway.server import project_receipt


class CapabilityTests(unittest.TestCase):
    def setUp(self):
        self.gpu = "NVIDIA GeForce RTX 4080"
        self.model = caps.IMAGE_PRIMARY
        self.config = {"image_studio": dict(
            release=caps.IMAGE_RELEASE, allow_account_ids=["a"], profiles=[dict(host="rig1", model=self.model, gpu_count=1)],
            devices=[self.gpu], features=["inpaint", "portable", "custom"])}
        self.contract = dict(template_id="comfyui-image", gpu_model=self.gpu, gpu_count=1, template_version="phase5s",
                             cuda_version="12.8", driver_min="580.178.04", driver_max_exclusive="581.0.0",
                             signature_required=True, sbom_required=True, registry_digest=caps.WAN_IMAGE,
                             image_digest=caps.WAN_IMAGE, cache_revisions=dict([studio.PINS[studio.FLUX]]))

    def grant(self, owner="a", **kw):
        return caps.image_contract(self.config, owner, "rig1", self.model, 1, {**self.contract, **kw})

    def test_exact_owner_model_and_device(self):
        self.assertEqual(self.grant()["image_features"], ["inpaint"])
        self.assertNotIn("image_studio", self.grant("b"))
        for changes in (dict(gpu_model=self.gpu+" SUPER"), dict(sbom_required=False), dict(signature_required=False),
                        dict(gpu_count=2), dict(image_digest="wrong"), dict(cache_revisions={}),
                        dict(driver_min="0"), dict(template_version="unknown"), dict(cuda_version="12.9")):
            self.assertNotIn("image_studio", self.grant(**changes))
        self.config["image_studio"]["release"] = "stale"
        self.assertNotIn("image_studio", self.grant())

    def test_temporary_access_expires_and_portability_requires_both_policies(self):
        self.config["image_studio"].update(temporary=["a"],expires=100,signed_projects=True)
        with patch("time.time",return_value=99):
            self.assertNotIn("portable",self.grant()["image_features"])
            self.config["creator_portability"] = {"enabled":True}
            self.assertIn("portable",self.grant()["image_features"])
        with patch("time.time",return_value=100):
            self.assertNotIn("image_studio",self.grant())

    def test_agent_rechecks_runtime_and_cache(self):
        spec = dict(template_qualification=self.grant(), model_id=self.model, image_id=caps.WAN_IMAGE,
                    gpu_uuids=["one"], memory_mb=16384, vcpus=3,
                    model_cache_mounts=[dict(cache_id=k,revision=r) for k,r in studio.PINS.values()])
        self.assertEqual(caps.runtime_config("rig1",spec)["image_models"], [studio.FLUX,studio.SDXL])
        self.assertFalse(caps.runtime_config("rig2",spec))
        for change in (dict(model_cache_mounts=[]),dict(memory_mb=16383),dict(image_id="bad"),
                       dict(gpu_uuids=["one","two"]),dict(model_id="other")):
            self.assertFalse(caps.runtime_config("rig1",{**spec, **change}))
        spec["model_cache_mounts"][1]["revision"] = "drift"
        self.assertFalse(caps.runtime_config("rig1",spec))

    def test_promotion_cannot_expand_the_production_trials(self):
        from scripts.phase28.release import validate_scope
        current=dict(devices=["NVIDIA GeForce RTX 5080","NVIDIA GeForce RTX 4080"],
                     features=["enhance","photo","large","ultra","remove","expand"])
        def verify(devices, features, revision="92998605ad4c"):
            validate_scope(revision,"founder",devices,features,current)
        verify(["4080","5080"],["enhance","photo","large"])
        for devices, features in [
                (["4080"],["large"]), (["5080"],["photo"]), (["5080"],["inpaint"]),
                (["4080s"],["enhance"]), (["5080"],["enhance","photo","ultra"]),
                (["5080"],["remove"]), (["5080"],["expand"])]:
            with self.subTest(devices=devices,features=features), self.assertRaises(RuntimeError):
                verify(devices,features)
        with self.assertRaises(RuntimeError):
            verify(["5080"],["large"],"other-build")
        self.config["image_studio"]["features"]=current["features"][:3]
        self.assertEqual(self.grant()["image_features"],["enhance"])


class ImageWorkspaceTests(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.base = Path(work.name)/"ComfyUI"
        for name in ("input","output"):
            (self.base/name).mkdir(parents=True)
        self.store = self.open()
        self.im = Image.new("RGBA",(64,64),(11,22,33,64))
        self.asset = dict(self.store.save_image(self.im),name="original")
        self.doc = dict(schema=1,id=uuid.uuid4().hex,title="Campaign",version=0,width=64,height=64,
            original=self.asset["src"],assets=[self.asset],layers=[
                dict(type="image",id=uuid.uuid4().hex,name="Original",opacity=.7,x=-2,y=5,w=64,h=64,
                     angle=90,src=self.asset["src"],blend="multiply",adjust={"exposure":20})])
        self.doc.update(self.store.save(self.doc))
        self.request = dict(project=self.doc["id"],id=uuid.uuid4().hex,model=studio.FLUX,operation="generate",
                            steps=4,width=1024,height=1024,seed=0,prompt="A ceramic jug")

    def open(self):
        return studio.Store(self.base,app,[studio.FLUX,studio.SDXL],features=["portable","inpaint"])

    def test_round_trip_conflict_and_missing_assets(self):
        reopened = self.open()
        self.assertEqual(reopened.project(self.doc["id"]),dict(self.doc,missing=[]))
        self.assertEqual(len(reopened.list_projects()),1)
        self.assertEqual(reopened.image(self.asset["src"]).tobytes(), self.im.tobytes())
        reopened.save(dict(self.doc,title="Updated"))
        with self.assertRaises(app.CreatorConflict):
            self.store.save(self.doc)
        (reopened.root/(self.asset["src"]+".png")).unlink()
        self.assertEqual(reopened.project(self.doc["id"])["missing"], [self.asset["src"]])

    def test_bounded_project_schema(self):
        for changes in (dict(width=4097),dict(height=True),dict(schema=9),dict(layers=[dict(type="unknown")]),
                        dict(layers=self.doc["layers"]*2),dict(title=""),dict(assets=[dict(self.asset,src="../file")])):
            with self.assertRaises(ValueError):
                self.store.save(dict(self.doc,**changes))
        with self.assertRaises(ValueError):
            studio.parse(b'{"schema":1,"schema":2}')

    def test_tamper_and_nofollow(self):
        path = self.store.root/(self.asset["src"]+".png")
        path.write_bytes(b"corrupt")
        with self.assertRaises(ValueError):
            self.store.image(self.asset["src"])
        path.unlink()
        path.symlink_to(self.store.root/(self.doc["id"]+".project"))
        with self.assertRaises(OSError):
            self.store.image(self.asset["src"])
        for bad in ("..", "a/"+"f"*32, "F"*32):
            with self.assertRaises(ValueError):
                self.store.project(bad)

    def test_mask_and_native_pixel_preservation(self):
        mask = Image.new("RGBA",self.im.size)
        mask.putpixel((27,31),(0,0,0,255))
        second = Image.new("RGBA",self.im.size,(100,110,120,255))
        output = studio.composite(self.im,second,mask)
        self.assertEqual(output.getpixel((27,31)), second.getpixel((27,31)))
        output.putpixel((27,31),self.im.getpixel((27,31)))
        self.assertEqual(output.tobytes(),self.im.tobytes())
        with self.assertRaises(ValueError):
            studio.composite(self.im,second,mask.resize((32,32)))

    def test_localized_crop_and_expansion_respect_original_coordinates(self):
        from PIL import ImageChops
        mask = Image.new("RGBA",(512,512))
        mask.paste("white",(384,111,450,178))
        original = Image.new("RGBA",mask.size,"navy")
        damaged = original.copy()
        damaged.paste("red",(384,111,450,178))
        repaired = studio.background_seed(damaged,mask)
        self.assertEqual(repaired.getpixel((410,140)),(0,0,128))
        patch, engine_mask, bounds = studio.localized_input(original, mask)
        self.assertEqual(patch.size,mask.size)
        self.assertEqual(engine_mask.size,patch.size)
        result = studio.finish_mask(original,Image.new("RGBA",patch.size,"red"),mask,bounds)
        self.assertEqual(result.getpixel((403,140)),(255,0,0,255))
        self.assertEqual(result.getpixel((383,140)),original.getpixel((383,140)))
        border = Image.new("RGBA",mask.size,"white")
        keep = (80,50,421,478)
        border.paste((0,0,0,0),keep)
        out = studio.finish_mask(original,Image.new("RGBA",mask.size,"red"),border)
        self.assertIsNone(ImageChops.difference(original.crop(keep),out.crop(keep)).convert("RGB").getbbox())
        self.assertEqual(out.getpixel((0,0)),(255,0,0,255))
        with self.assertRaises(ValueError):
            studio.extended_input(original,mask)

    def test_image_receipt_needs_live_permission_on_bound_session(self):
        from types import SimpleNamespace
        from urllib.parse import urlsplit
        from gateway.server import Handler, ServiceClientError
        secret = os.urandom(32)
        path = self.base/"key"
        path.write_bytes(secret)
        path.chmod(0o600)
        grant = {"active":True}
        session = dict(id="x",user_id="owner",workspace_path_id="w",application_kind="comfyui")
        h = SimpleNamespace(command="POST",headers={"X-Project-Receipt":"untrusted"},
          config={"creator_transfer_key_file":str(path),"creator_portability":{"enabled":True,"allow_account_ids":[]}},
          runtime=SimpleNamespace(authorize=lambda session,force: grant if force else {}))
        def request():
            return Handler._application_request_bytes(h,session,urlsplit("/workspace/w/proxy/api/creator/portable/export"),
                                                     upgrade=False,body=studio.encode({"digest":"1"*64}))
        with self.assertRaises(ServiceClientError):
            request()
        grant["image_portability"]=True
        data = request()
        self.assertNotIn(b"untrusted",data)
        self.assertIn(project_receipt(secret,"owner","1"*64).encode(),data)
        grant["active"]=False
        with self.assertRaises(ServiceClientError):
            request()

    def test_queue_limits_replay_and_recovery(self):
        self.store.worker = object()
        first = self.store.submit(self.request)
        self.assertEqual(self.store.submit(self.request), first)
        with self.assertRaises(ValueError):
            self.store.submit(dict(self.request,seed=10))
        for _ in range(11):
            self.store.submit(dict(self.request,id=uuid.uuid4().hex))
        with self.assertRaises(ValueError):
            self.store.submit(dict(self.request,id=uuid.uuid4().hex))
        self.store.cancel(self.request["id"])
        jobs = self.open().snapshot()["jobs"]
        self.assertEqual(jobs[0]["state"],"cancelled")
        self.assertTrue(all(j["state"]=="failed" for j in jobs[1:]))
        self.store.write("queue.json",b"{")
        restored = self.open()
        self.assertTrue(restored.snapshot()["warning"])
        self.assertEqual(restored.project(self.doc["id"])["title"],"Campaign")
        with self.assertRaises(ValueError):
            restored.submit(self.request)

    def test_queue_cancel_and_failure_do_not_drop_successes(self):
        ready, resume = threading.Event(),threading.Event()
        def execute(job):
            if job["settings"]["seed"]==0:
                ready.set()
                resume.wait(2)
                if job.get("cancel"):
                    raise InterruptedError
            if job["settings"]["seed"]==1:
                raise RuntimeError("private engine details")
            return self.asset
        with patch.object(self.store,"run",execute):
            self.store.submit(self.request)
            self.assertTrue(ready.wait(2))
            worker = self.store.worker
            for seed in [1,2]:
                self.store.submit(dict(self.request,id=uuid.uuid4().hex,seed=seed))
            self.store.cancel(self.request["id"])
            resume.set()
            worker.join(3)
            self.assertFalse(worker.is_alive())
        jobs = self.open().snapshot()["jobs"]
        self.assertEqual([j["state"] for j in jobs],["cancelled","failed","complete"])
        self.assertNotIn("private",jobs[1]["error"])
        self.assertEqual(jobs[-1]["output"], self.asset)

    def test_request_validation(self):
        for changes in (dict(width=4096),dict(width=700),dict(prompt=" "),dict(seed=True),dict(seed=-1),
                        dict(model="unsupported"),dict(negative="bad"),dict(steps=5),dict(operation="expand"),
                        dict(operation="enhance"),dict(operation="inpaint",mask="f"*64,source="e"*64)):
            with self.assertRaises(ValueError):
                self.store.validate_request(dict(self.request,**changes))

    def test_video_references_from_signed_assets_and_retry(self):
        from coresome import creator_portability as transfer
        from coresome.creator_queue import CreatorQueue
        from PIL import Image
        from unittest.mock import patch
        second = dict(self.store.save_image(Image.new("RGB",(70,50),"gold")),name="second")
        self.doc["assets"].append(second)
        saved = self.store.save(self.doc)
        body = dict(id=saved["id"],version=saved["version"])
        digest = self.store.archive(body,"prepare")["digest"]
        secret = os.urandom(32)
        receipt = dict(digest=digest,seal=project_receipt(secret,"owner",digest))
        name = self.store.archive({**body,**receipt},"export")["filename"]
        other = self.base.parent/"private-video"
        other.mkdir()
        q = CreatorQueue(other/"ComfyUI",None,None,start=False)
        self.addCleanup(q.close)
        folder = q.base/"input"
        source = folder/name
        shutil.copyfile(self.base/"output"/name,source)
        def copy(inspect=False,**updates):
            payload = dict(receipt,file=name,kind="image-v1",images=[1,0],confirm=True)
            return transfer.image_references(q,dict(payload,**updates),studio.archive_index,inspect=inspect)
        self.assertEqual([x["name"] for x in copy(True)["images"]],["original","second"])
        for update in (dict(file="../"+name),dict(confirm=False),dict(images=[True]),dict(images=[0,0]),
                       dict(images=[-1]),dict(images=[2]),dict(seal=project_receipt(secret,"other",digest))):
            with self.assertRaises(ValueError):
                copy(**update)
        with patch.object(q,"_workspace_space",side_effect=ValueError("quota")),self.assertRaises(ValueError):
            copy()
        self.assertFalse(list(folder.glob("*.png")))
        original = folder/("ImageStudio-"+self.asset["src"]+".png")
        original.write_bytes(b"existing file")
        with self.assertRaises(ValueError):
            copy()
        self.assertEqual(list(folder.glob("*.png")),[original])
        self.assertEqual(original.read_bytes(),b"existing file")
        original.unlink()
        first = copy()
        self.assertEqual(first,copy())
        self.assertEqual(len(first["files"]),2)
        for path,asset in zip(first["files"],(second,self.asset)):
            self.assertEqual((folder/path).read_bytes(),(self.store.root/(asset["src"]+".png")).read_bytes())
        raw = source.read_bytes()
        source.write_bytes(raw[:-1]+bytes([raw[-1]^1]))
        for inspect in (True,False):
            with self.assertRaisesRegex(ValueError,"media changed"):
                copy(inspect=inspect)

    def test_archive_roundtrip_account_binding_tamper_and_retry(self):
        body = dict(id=self.doc["id"],version=1)
        digest = self.store.archive(body,"prepare")["digest"]
        secret = os.urandom(32)
        receipt = dict(digest=digest,seal=project_receipt(secret,"owner",digest))
        name = self.store.archive({**body,**receipt},"export")["filename"]
        path = self.base/"input"/name
        shutil.copyfile(self.base/"output"/name,path)
        request = dict(file=name,**receipt)
        self.assertEqual(self.store.archive(request,"inspect")["images"],1)
        for changes in (dict(seal=project_receipt(secret,"stranger",digest)),dict(file="../"+name)):
            with self.assertRaises(ValueError):
                self.store.archive(dict(request,**changes),"inspect")
        with self.assertRaises(ValueError):
            self.store.archive(request,"import")
        restored = self.store.archive(dict(request,confirm=True),"import")
        self.assertNotEqual(restored["id"],self.doc["id"])
        self.assertEqual(self.store.archive(dict(request,confirm=True),"import"),restored)
        self.assertEqual(self.store.project(restored["id"])["layers"],self.doc["layers"])
        with path.open("ab") as stream:
            stream.write(b"x")
        with self.assertRaises(ValueError):
            self.store.archive(request,"inspect")

    def test_batch_zip_and_invalid_media(self):
        name = self.store.bundle({"images":[self.asset["src"]]*2})["filename"]
        with zipfile.ZipFile(self.base/"output"/name) as z:
            self.assertEqual(z.namelist(),["image-001.png","image-002.png"])
            self.assertEqual(studio.decode(z.read("image-002.png")).tobytes(),self.im.tobytes())
        for data in (b"not an image",studio.png(Image.new("RGB",(4097,16)))):
            with self.assertRaises(ValueError):
                studio.media.decode_reference(io.BytesIO(data))

    def test_quality_gate_is_independent_of_standard_enhancement(self):
        request=dict(operation="enhance",project=self.doc["id"],source=self.asset["src"],
                     edge=4096,restore=False,intensity=45)
        self.store.features=frozenset(["enhance"])
        with self.assertRaises(ValueError):
            self.store.validate_request(request)
        self.store.features=frozenset(["enhance","photo"])
        self.assertEqual(self.store.validate_request(request)["edge"],4096)
        for changes in (dict(edge=8192),dict(factor=4),dict(intensity=0),dict(intensity=1.5),
                        dict(edge=True),dict(restore=1),dict(edge=-1)):
            with self.assertRaises(ValueError):
                self.store.validate_request(dict(request,**changes))
        self.store.features=frozenset(["enhance","photo","ultra"])
        self.assertEqual(self.store.validate_request(dict(request,edge=8192))["edge"],8192)

    def test_master_is_bound_to_archive_and_separate_from_upload_path(self):
        im=Image.new("RGBA",(7680,32),(0,0,50,180))
        with self.assertRaises(ValueError):
            self.store.save_image(im)
        with self.assertRaises(ValueError):
            studio.decode(studio.png(im))
        a=dict(self.store.save_image(im,master=True),name="Neural enlargement",source=self.asset["src"])
        with Image.open(self.store.root/(a["src"]+".preview.png")) as preview:
            self.assertEqual(preview.width,1536)
        self.doc["assets"].append(a)
        body=self.store.save(self.doc)
        digest=self.store.archive(body,"prepare")["digest"]
        receipt=dict(digest=digest,seal=project_receipt(os.urandom(32),"owner",digest))
        name=self.store.archive({**body,**receipt},"export")["filename"]
        shutil.copyfile(self.base/"output"/name,self.base/"input"/name)
        restored=self.store.archive(dict(file=name,confirm=True,**receipt),"import")
        self.assertEqual(self.store.project(restored["id"])["assets"][-1],a)
        with zipfile.ZipFile(self.base/"output"/self.store.bundle({"images":[a["src"]]})["filename"]) as z:
            self.assertEqual(studio.decode(z.read("image-001.png"),master=True).tobytes(),im.tobytes())

    def test_native_large_generation_is_klein_only_and_not_a_free_form_graph(self):
        for size in studio.NATIVE_KLEIN:
            req=dict(self.request,width=size[0],height=size[1])
            with self.assertRaises(ValueError):
                self.store.validate_request(req)
        self.store.features=frozenset(["large"])
        for size in studio.NATIVE_KLEIN:
            req=dict(self.request,width=size[0],height=size[1])
            self.assertEqual(self.store.validate_request(req)["width"],size[0])
            for change in (dict(model=studio.SDXL),dict(operation="edit",source=self.asset["src"]),
                           dict(width=float(size[0])),dict(height=3072)):
                with self.assertRaises(ValueError):
                    self.store.validate_request(dict(req,**change))
