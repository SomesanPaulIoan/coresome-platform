"""Private Studio grants, synthesis boundaries, cancellation and measured progress."""
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import uuid
import wave

from coresome import creator_capabilities as caps, creator_effects as effects, creator_music as music
from coresome.creator_queue import CreatorQueue, Conflict, Cancelled


def uid():
    return str(uuid.uuid4())


class EditorGrant(unittest.TestCase):
    def setUp(self):
        scope = self.scope = next(x for x in caps.VIDEO_SCOPES if x.renderer == caps.A14B)
        self.settings = {"creator_editor": dict(release=caps.EDITOR_RELEASE, allow_account_ids=["a"], profiles=[
            dict(host=scope.host, model=scope.model_id, gpu_count=scope.count)])}
        self.contract = dict(template_id="comfyui-video", gpu_count=scope.count, driver_min="580.178.04",
                             driver_max_exclusive="581.0.0", signature_required=True, sbom_required=True,
                             image_digest=scope.image_id, registry_digest=scope.registry_digest,
                             gpu_model="NVIDIA GeForce "+scope.gpu, cache_revisions=dict(scope.caches))

    def grant(self, account="a", **changes):
        s=self.scope
        return caps.editor_contract(self.settings,account,s.host,s.model_id,s.count,{**self.contract,**changes})

    def test_isolated_default_and_release(self):
        self.assertNotIn("creator_editor",self.grant("b"))
        for bad in (dict(signature_required=False),dict(cache_revisions={}),dict(gpu_count=6),
                    dict(sbom_required=False),dict(image_digest="unexpected"),dict(gpu_model="NVIDIA GeForce RTX 5080")):
            self.assertNotIn("creator_editor",self.grant(**bad))
        self.assertEqual(self.grant()["creator_editor"],caps.EDITOR_RELEASE)
        self.assertNotIn("creator_editor",self.contract)
        self.settings.clear()
        self.assertNotIn("creator_editor",self.grant())

    def test_private_acceptance_only_adds_reviewed_pins(self):
        s=self.scope
        with patch.dict(caps.SWITCHING_RELEASES,{s:(caps.creator_wan_i2v.MODEL,caps.WAN)}), \
                patch.dict(caps.MUSIC_RELEASES,{s:(music.MODEL,music.REVISION,s.registry_digest)}):
            before=self.contract["cache_revisions"].copy()
            self.assertEqual(self.grant()["cache_revisions"],before)
            self.settings["creator_editor"]["acceptance"]=True
            pins=self.grant()["cache_revisions"]
            self.assertEqual(pins[music.MODEL],music.REVISION)
            self.assertEqual(pins[caps.I2V_WEIGHTS[0]],caps.I2V_WEIGHTS[1])
            self.assertEqual(self.grant("b"),self.contract)
            self.assertNotIn("creator_editor",self.grant(cache_revisions={**before,music.MODEL:"changed"}))
            self.assertEqual(before,self.contract["cache_revisions"])

    def test_all_mounts_and_authoritative_pins_required(self):
        s=self.scope
        pins=dict(s.caches)
        pins.update([caps.I2V_WEIGHTS,(music.MODEL,music.REVISION),(effects.PLANNER,effects.REVISION)])
        spec=dict(template_qualification=self.grant(cache_revisions=pins),model_id=s.model_id,image_id=s.image_id,
                  gpu_uuids=list(range(s.count)),memory_mb=s.memory_mb,vcpus=s.vcpus,
                  model_cache_mounts=[dict(cache_id=k,revision=v) for k,v in pins.items()])
        with patch.dict(caps.SWITCHING_RELEASES,{s:(caps.WAN,caps.creator_wan_i2v.MODEL)}), \
             patch.dict(caps.MUSIC_RELEASES,{s:(music.MODEL,music.REVISION,s.registry_digest)}), \
             patch.dict(caps.EFFECT_RELEASES,{s:(effects.PLANNER,effects.REVISION,s.registry_digest)}):
            self.assertEqual(caps.runtime_config(s.host,spec)["creator_models"],[s.renderer,caps.WAN,caps.creator_wan_i2v.MODEL])
            self.assertEqual(caps.runtime_config(s.host,spec)["creator_music"],music.REVISION)
            self.assertEqual(caps.runtime_config(s.host,spec)["creator_effects"],effects.REVISION)
            for name,key in [(music.MODEL,"creator_music"),(effects.PLANNER,"creator_effects"),(caps.I2V_WEIGHTS[0],"creator_models")]:
                reduced=dict(spec,model_cache_mounts=[m for m in spec["model_cache_mounts"] if m["cache_id"]!=name])
                self.assertNotIn(key,caps.runtime_config(s.host,reduced))
                altered=dict(spec,template_qualification=self.grant(cache_revisions={**pins,name:"wrong"}))
                self.assertNotIn(key,caps.runtime_config(s.host,altered))
            spec["template_qualification"].pop("creator_editor")
            self.assertEqual(caps.runtime_config(s.host,spec),{"creator_studio":True})

    def test_secondary_model_does_not_inherit_standalone_resolution(self):
        controls=caps.model_controls(caps.A14B,caps.WAN)
        self.assertEqual([x["id"] for x in controls["presets"]],["16:9"])
        self.assertEqual(controls["native_sizes"],[dict(size=(832,480),frames=(49,))])
        self.assertGreater(len(caps.model_controls(caps.WAN,caps.WAN)["native_sizes"]),1)


class Audio(unittest.TestCase):
    def setUp(self):
        work=tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root=Path(work.name)
        self.q=CreatorQueue(self.root/"ComfyUI",None,None,start=False)
        self.addCleanup(self.q.close)
        project=self.q.save_project(dict(request_id=uid(),title="Ocean",scenes=[dict(id=uid())]))
        self.body=dict(id=project["id"],version=project["version"],request_id=uid(),prompt="Ocean surf",seconds=3)

    def test_explicit_bounds(self):
        for key,value in (("seed",-1),("seed",2**32),("seconds",True),("seconds",61),("seconds",0),
                          ("intensity",0),("intensity","50"),("intensity",101),("prompt"," "),("prompt","a"*361)):
            with self.assertRaises(ValueError):
                effects.settings({**self.body,key:value})

    def test_effect_publication_and_revalidation(self):
        with patch.object(effects,"ready",return_value=True):
            with self.assertRaises(Conflict):
                self.q.sound_effect(self.body)
            self.q.effects_enabled=True
            job=self.q.sound_effect(self.body)
            self.assertEqual(self.q.sound_effect(self.body)["id"],job["id"])
            with self.assertRaises(Conflict):
                self.q.soundtrack(self.body)
            self.assertEqual(job["kind"],"effect")
        with patch.object(effects,"ready",return_value=False):
            self.q._execute(self.q._take())
        self.assertEqual(self.q.get_job(job["id"])["state"],"failed")

    def test_synthesis(self):
        import numpy as np
        for layer in effects.LAYERS:
            path=self.root/"preview.wav"
            settings=effects.settings(dict(seed=5511,seconds=1,prompt=layer))
            result=effects.synthesize(settings,{layer:1.},path)
            self.assertGreater(result["rms"],.0001)
            with wave.open(str(path)) as f:
                self.assertEqual((f.getnchannels(),f.getsampwidth(),f.getnframes(),f.getframerate()),(2,2,48000,48000))
                data=np.frombuffer(f.readframes(48000),dtype="<i2")
                self.assertLess(np.abs(data).max(),32767)
                self.assertFalse(data[:2].any() or data[-2:].any())
            before=path.read_bytes()
            effects.synthesize(settings,{layer:1.},path)
            self.assertEqual(before,path.read_bytes())

    def test_worker_progress_never_displays_untrusted_text(self):
        job=self.q.submit(dict(request_id=uid(),prompt="Coast"))
        key=job["id"]
        self.q._take()
        with self.q._signals(key) as (writer,observe):
            os.write(writer,b"L")
            observe()
            self.assertEqual(self.q.get_job(key)["operation"],"Loading weights")
            os.write(writer,b"hidden details!")
            observe()
            self.assertEqual(self.q.get_job(key)["operation"],"Loading weights")
        self.q._state(key,"encoding")
        self.q._encoded(key,24,120)
        self.assertEqual(self.q.get_job(key)["progress"],dict(step=24,steps=120,unit="frames"))
        self.q._operation(key,"Finalizing MP4")
        self.assertNotIn("progress",self.q.get_job(key))
        self.q.cancel(key)
        with self.assertRaises(Cancelled):
            self.q._encoded(key,48,120)
