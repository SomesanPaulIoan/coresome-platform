"""Release-specific gates. The original signed workspace tests remain unchanged."""
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image, ImageChops
from coresome import application_server as app, creator_capabilities as caps, creator_image_models as models
from coresome import creator_subject as subject, creator_resolve as sr, image_studio as studio


class Runtime(unittest.TestCase):
    def contract(self, host, device):
        features=["inpaint","remove","expand","enhance","large","photo","ultra","segment","resolve","base","zimage"]
        gpu="NVIDIA GeForce RTX "+device
        row=dict(template_id="comfyui-image",gpu_model=gpu,gpu_count=1,template_version="phase5s",
                 cuda_version="12.8",driver_min="580.178.04",driver_max_exclusive="581.0.0",
                 signature_required=True,sbom_required=True,registry_digest=caps.WAN_IMAGE,min_vcpus=2,
                 image_digest=caps.IMAGE_DEVICES[host,gpu],cache_revisions=dict([studio.PINS[studio.FLUX]]))
        policy=dict(release=caps.IMAGE_RELEASE,allow_account_ids=["a"],devices=[gpu],features=features,
                    profiles=[dict(host=host,model=caps.IMAGE_PRIMARY,gpu_count=1)],qualified={host+"/"+gpu:features})
        config=dict(image_studio=policy)
        grant=caps.image_contract(config,"a",host,caps.IMAGE_PRIMARY,1,row)
        self.assertEqual(grant["image_studio"],caps.IMAGE_RELEASE)
        self.assertEqual(caps.image_contract(config,"b",host,caps.IMAGE_PRIMARY,1,row),row)
        policy["qualified"]={}
        self.assertEqual(caps.image_contract(config,"a",host,caps.IMAGE_PRIMARY,1,row),row)
        return grant

    def test_pilot_does_not_expand_founder_scope(self):
        grant=self.contract("rig2","4090")
        row={**grant,"cache_revisions":dict([studio.PINS[studio.FLUX]])}
        del row["image_studio"],row["image_features"]
        gpu=row["gpu_model"]
        old=dict(release=caps.IMAGE_PREVIOUS,allow_account_ids=["owner"],devices=[],profiles=[])
        policy=dict(release=caps.IMAGE_RELEASE,allow_account_ids=["owner","qa"],devices=[gpu],
                    profiles=[dict(host="rig2",model=caps.IMAGE_PRIMARY,gpu_count=1)],qualified={"rig2/"+gpu:[]},
                    features=[],temporary=["qa"],expires=10,previous=old)
        def resolve(user):
            return caps.image_contract({"image_studio":policy},user,"rig2",caps.IMAGE_PRIMARY,1,row)
        with patch("time.time",return_value=9):
            self.assertEqual(resolve("owner"),row)
            self.assertEqual(resolve("qa")["image_studio"],caps.IMAGE_RELEASE)
            self.assertEqual(resolve("other"),row)
        self.assertEqual(resolve("qa"),row)

    def test_exact_caps_and_mounted_immutable_revisions(self):
        for host,device in [("rig1","4080"),("rig1","4080 SUPER"),("rig2","4090"),("rig3","5080"),("rig4","5080")]:
            with self.subTest(host=host,device=device):
                contract=self.contract(host,device)
                spec=dict(template_qualification=contract,model_id=caps.IMAGE_PRIMARY,image_id=contract["image_digest"],
                          gpu_uuids=["one"],memory_mb=20480 if host=="rig2" else 16384,vcpus=2,
                          model_cache_mounts=[dict(cache_id=k,revision=r) for k,r in contract["cache_revisions"].items()])
                runtime=caps.image_runtime_config(host,spec)
                self.assertIn("ultra",runtime["image_features"])
                self.assertIn("segment",runtime["image_features"])
                self.assertEqual("compact" in runtime["image_features"],host in ("rig3","rig4"))
                self.assertEqual(len(runtime["image_models"]),2 if host=="rig1" else 4)
                for drift in (dict(vcpus=1),dict(memory_mb=8192),dict(gpu_uuids=["one","two"]),
                              dict(model_cache_mounts=spec["model_cache_mounts"][:-1])):
                    self.assertFalse(caps.image_runtime_config(host,{**spec,**drift}))
                spec["model_cache_mounts"][-1]["revision"]="wrong"
                self.assertFalse(caps.image_runtime_config(host,spec))

    def test_pins_match_authority(self):
        for flag,(cache,rev) in caps.IMAGE_ADDITIONS.items():
            raw=json.loads((Path(__file__).resolve().parents[1]/"models/candidates"/(cache+".json")).read_bytes())
            self.assertTrue(raw["license"]["redistribution_allowed"])
            self.assertEqual(raw["revision"],rev)
            if flag=="segment":
                self.assertEqual((cache,rev),(subject.CACHE,subject.REVISION))
                pins=[(subject.FILE,subject.SIZE,subject.SHA)]
            else:
                self.assertEqual(rev,models.PINS[cache])
                pins=list(models.FILES[cache])
            self.assertEqual(pins,[(r["path"],r["size_bytes"],r["sha256"]) for r in raw["files"]])

    def test_requests(self):
        with tempfile.TemporaryDirectory() as path:
            q=studio.Store(Path(path)/"ComfyUI",app,[studio.FLUX,studio.SDXL,*models.PINS],features=["enhance","photo"])
            doc=dict(id="a"*32,schema=1,title="Proof",version=0,width=1024,height=1024,layers=[],assets=[])
            q.save(doc)
            data=dict(project=doc["id"],operation="segment",source="d"*64)
            with self.assertRaises(ValueError):
                q.validate_request(data)
            enhancement=dict(data,operation="enhance",edge=8192,profile="preserve",restore=False)
            with self.assertRaises(ValueError):
                q.validate_request(enhancement)
            q.features=frozenset(["segment","enhance","photo","resolve","ultra"])
            self.assertEqual(q.validate_request(data),data)
            self.assertEqual(q.validate_request(enhancement)["edge"],8192)
            for change in (dict(profile="creative"),dict(profile=None),dict(edge=8193),dict(intensity=101)):
                with self.assertRaises(ValueError):
                    q.validate_request({**enhancement,**change})
            fixed=dict(project=doc["id"],operation="generate",model=models.ZIMAGE,width=1024,height=1024,
                       steps=9,seed=12,prompt="A red paper boat")
            self.assertEqual(q.validate_request(fixed),fixed)
            for change in (dict(operation="edit"),dict(width=512),dict(steps=50),dict(negative="x")):
                with self.assertRaises(ValueError):
                    q.validate_request({**fixed,**change})

    def test_graph_identity(self):
        with patch.object(app,"_comfy_shared_files",return_value=[]), patch.object(app,"_comfy_model_state",return_value={"state":"ready"}):
            for m,steps in [(models.ZIMAGE,9),(models.BASE,50)]:
                g=models.graph(app,m,1024,1024,"Test",2,compact=True)
                self.assertEqual(g["70"]["inputs"]["weight_dtype"],"fp8_e4m3fn")
                self.assertEqual(g["62" if m==models.BASE else "64"]["inputs"]["steps"],steps)

    def test_removal_keeps_external_pixels(self):
        source=Image.effect_noise((256,256),24).convert("RGBA")
        mask=Image.new("RGBA",source.size)
        mask.paste("white",(95,90,145,145))
        _,_,area=studio.localized_input(source,mask)
        result=studio.finish_mask(source,Image.new("RGBA",source.size,"grey"),mask,area,remove=True)
        changed=ImageChops.difference(source,result).convert("RGB")
        self.assertTrue(changed.getbbox())
        changed.paste("black",mask=mask.getchannel("A"))
        self.assertFalse(changed.getbbox())


@unittest.skipUnless(importlib.util.find_spec("torch") and importlib.util.find_spec("safetensors"),
                     "Inference dependencies required")
class Resolve(unittest.TestCase):
    def test_adaptive_overlap_alpha_and_dimensions(self):
        import torch
        torch.set_num_threads(2)
        source=Image.effect_noise((91,64),35).convert("RGBA")
        source.putalpha(Image.linear_gradient("L").resize(source.size))
        calls=[]
        result,stats=sr.resolve(source,330,tile=32,device="cpu",progress=lambda a,b:calls.append((a,b)))
        self.assertEqual(result.size,(330,232))
        self.assertEqual(calls[-1][0],calls[-1][1])
        self.assertEqual(stats["passes"],2)
        self.assertGreater(stats["tiles"],2)
        self.assertEqual(result.getchannel("A").tobytes(),source.getchannel("A").resize(result.size,Image.Resampling.LANCZOS).tobytes())
        source.putalpha(255)
        small,_=sr.resolve(source,182,tile=32,device="cpu")
        whole,_=sr.resolve(source,182,tile=256,device="cpu")
        self.assertLessEqual(max(x[1] for x in ImageChops.difference(small,whole).getextrema()),1)

    def test_cancel_integrity_and_oom(self):
        import torch
        source=Image.new("RGBA",(64,64),"teal")
        def stop():
            raise InterruptedError
        with self.assertRaises(InterruptedError):
            sr.resolve(source,128,check=stop,device="cpu")
        with patch.object(sr.pin,"SHA","bad"),self.assertRaises(ValueError):
            sr.resolve(source,128,device="cpu")
        call=sr._pass
        def fail_once(*args):
            if args[5]>64:
                raise torch.cuda.OutOfMemoryError()
            return call(*args)
        with patch.object(sr,"_pass",fail_once):
            _,stats=sr.resolve(source,128,device="cpu",tile=128)
            self.assertEqual(stats["retries"],1)
            self.assertEqual(stats["final_tile"],64)


class EdgeContinuity(unittest.TestCase):
    def test_patch_preserves_horizontal_shoreline_and_excludes_object(self):
        im=Image.new("RGBA",(512,512),"#057679")
        im.paste("#ffe8b0",(0,0,512,250))
        original=im.copy()
        im.paste("red",(234,239,282,260))
        mask=Image.new("RGBA",im.size)
        mask.paste("white",(216,210,302,282))
        _,_,area=studio.localized_input(im,mask)
        result=studio.finish_mask(im,Image.new("RGBA",im.size,"#56a49c"),mask,area,remove=True)
        for y in (237,248,250,258):
            self.assertLess(max(abs(a-b) for a,b in zip(result.getpixel((251,y)),original.getpixel((251,y)))),6)
        self.assertEqual(result.crop((0,0,212,512)).tobytes(),im.crop((0,0,212,512)).tobytes())

    def test_extension_interior_and_no_premature_transition(self):
        original=Image.new("RGBA",(640,512),"#947643")
        mask=Image.new("RGBA",original.size,"white")
        mask.paste((0,0,0,0),(128,0,512,512))
        result=studio.finish_mask(original,Image.new("RGB",original.size,"#127e90"),mask)
        self.assertEqual(result.crop((128,0,512,512)).tobytes(),original.crop((128,0,512,512)).tobytes())
        self.assertEqual(result.getpixel((0,193))[:3],(18,126,144))
        self.assertEqual(result.getpixel((127,193)),original.getpixel((128,193)))

    def test_texture_tracks_selected_axis_without_copying_the_object(self):
        import numpy as np
        rng=np.random.default_rng(42)
        image=np.zeros((180,240,3),dtype="uint8")
        image[:]=np.array([60,135,190],dtype="uint8")
        image[:90, :, 1]=202
        image+=rng.integers(0,20,size=image.shape,dtype="uint8")
        src=Image.fromarray(image).convert("RGBA")
        src.paste("red",(94,55,145,124))
        mask=Image.new("RGBA",src.size)
        mask.paste("white",(90,52,149,128))
        for mode in (None,Image.Transpose.TRANSPOSE):
            a,b=(src,mask) if mode is None else (src.transpose(mode),mask.transpose(mode))
            result=studio.repair_context(a,Image.new("RGBA",a.size,"teal"),b)
            if mode is not None:
                result=result.transpose(mode)
            pixels=np.asarray(result)[60:80,98:140,0]
            self.assertGreater(float(pixels.std()),3.)
            self.assertLess(float(pixels.max()),105.)
