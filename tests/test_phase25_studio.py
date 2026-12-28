"""Private workspace tests. A passing test never changes the commercial hardware allowlist."""
import json
import shutil
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import uuid
import wave

from coresome import creator_capabilities as caps, creator_music, creator_portability as transfer, creator_timeline as timeline
from coresome.creator_queue import CreatorQueue, Conflict, Cancelled


def uid():
    return str(uuid.uuid4())


def clip(track, at=0, duration=24, **extra):
    return dict(id=uid(), track=track, at=at, duration=duration, **extra)


def document(*clips, **tracks):
    return dict(schema=1, fps=24, tracks=tracks, clips=list(clips))


class Workspace(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name) / "ComfyUI"
        self.q = CreatorQueue(self.root, None, None, start=False)
        self.addCleanup(lambda: self.q.close())
        self.p = self.q.save_project(dict(request_id=uid(), title="Dawn", scenes=[dict(id=uid())]))
        self.version = dict(id=self.p["id"], version=self.p["version"])

    def test_exact_cache_and_hardware(self):
        for scope in caps.VIDEO_SCOPES:
            args = (scope.host, "NVIDIA GeForce " + scope.gpu, scope.count, scope.model_id)
            grant = caps.catalog_workspace(*args, dict(scope.caches), False)
            self.assertEqual(grant["tier"], "Essential" if scope.renderer == caps.WAN else "Pro")
            self.assertEqual(grant["models"][0]["id"], scope.renderer)
            self.assertFalse(grant["models"][0]["cache_ready"])
            self.assertIsNone(caps.catalog_workspace(*args, {}, True))
            self.assertIsNone(caps.catalog_workspace("wrong", *args[1:], dict(scope.caches), True))

    def test_signed_acceptance_is_scoped_to_account_hardware_cache_and_release(self):
        for scope, digest in caps.AUDIO_IMAGES.items():
            contract = dict(template_id="comfyui-video", signature_required=True, sbom_required=True,
                            driver_min="580.178.04", driver_max_exclusive="581.0.0",
                            gpu_model="NVIDIA GeForce " + scope.gpu, registry_digest=digest,
                            image_digest=digest if scope == caps.ESSENTIAL_4090 else scope.image_id,
                            gpu_count=scope.count, cache_revisions=dict(scope.caches))
            profile = dict(host=scope.host, model=scope.model_id, gpu_count=scope.count)
            config = dict(creator_editor=dict(release=caps.EDITOR_RELEASE, acceptance=True,
                          allow_account_ids=["qa"], profiles=[profile]))
            args = (scope.host, scope.model_id, scope.count, contract)
            self.assertIs(caps.editor_contract(config, "other", *args), contract)
            grant = caps.editor_contract(config, "qa", *args)
            catalog_args = (scope.host, contract["gpu_model"], scope.count, scope.model_id,
                            grant["cache_revisions"], True)
            public = caps.catalog_workspace(*catalog_args)
            self.assertEqual(len(public["models"]), 1)
            self.assertNotIn("music", public)
            scoped = caps.catalog_workspace(*catalog_args, grant=grant)
            self.assertTrue(scoped["effects"] and scoped["music"])
            self.assertEqual(len(scoped["models"]), 3 if scope in caps.PRO_WORKSPACES else 1)
            stale = caps.catalog_workspace(*catalog_args, grant={**grant, "signature_required": False})
            self.assertEqual(stale, public)
            spec = dict(model_id=scope.model_id, vcpus=scope.vcpus, memory_mb=scope.memory_mb,
                        image_id=contract["image_digest"], gpu_uuids=list(range(scope.count)),
                        model_cache_mounts=[dict(cache_id=n, revision=v) for n,v in grant["cache_revisions"].items()],
                        template_qualification=grant)
            app = caps.runtime_config(scope.host, spec)
            self.assertIn("creator_effects", app)
            self.assertIn("creator_music", app)
            self.assertEqual(len(caps.workspace_models(scope.renderer, app)), 3 if scope in caps.PRO_WORKSPACES else 1)
            self.assertEqual(caps.workspace_models(scope.renderer, {**app, "creator_editor": None}), (scope.renderer,))
            spec["model_cache_mounts"] = spec["model_cache_mounts"][:len(scope.caches)]
            degraded = caps.runtime_config(scope.host, spec)
            self.assertNotIn("creator_effects", degraded)
            self.assertNotIn("creator_music", degraded)
            self.assertEqual(caps.workspace_models(scope.renderer, degraded), (scope.renderer,))

    def test_no_self_grants(self):
        self.assertEqual(caps.workspace_models(caps.WAN, {"creator_models": [caps.WAN,caps.A14B]}), (caps.WAN,))
        with self.assertRaises(ValueError):
            self.q.submit(dict(request_id=uid(), renderer=caps.A14B, prompt="Dawn"))
        with self.assertRaises(Conflict):
            self.q.soundtrack(dict(request_id=uid(), **self.version, prompt="Light", seconds=30))

    def test_repeated_switch_releases_only_resident_worker(self):
        self.q.previous_renderer = caps.WAN
        job = self.q.submit(dict(request_id=uid(), prompt="Dawn"))
        with patch.object(self.q, "_wait_until_idle"), patch.object(self.q, "_call") as call, \
                patch("subprocess.check_output", return_value="272\n272\n") as check:
            self.q._switch(job["id"], caps.A14B)
            self.q._switch(job["id"], caps.A14B)
            call.assert_called_once_with("/free", {"unload_models": True, "free_memory": True})
            check.assert_called_once()

    def test_cancel_while_releasing(self):
        self.q.previous_renderer = caps.WAN
        job = self.q.submit(dict(request_id=uid(), prompt="Dawn"))
        with patch.object(self.q, "_wait_until_idle"), patch.object(self.q, "_call"), \
                patch.object(self.q, "_check", side_effect=Cancelled):
            with self.assertRaises(Cancelled):
                self.q._switch(job["id"], caps.A14B)
        self.assertEqual(self.q.previous_renderer, caps.WAN)

    def test_handoff_and_recovery(self):
        first = self.q.submit(dict(request_id=uid(), aspect="16:9", prompt="First"))
        follow = dict(request_id=uid(), aspect="16:9", prompt="Continue", continue_from=first["id"],
                      project_id=self.p["id"], version=self.p["version"], endpoint="first")
        second = self.q.submit(follow)
        self.assertEqual(second["id"], self.q.submit(follow)["id"])
        self.assertEqual(second["settings"]["endpoint"], "first")
        self.q._take()
        self.q.close()
        self.q = CreatorQueue(self.root, None, None, start=False)
        self.assertTrue(self.q.snapshot()["paused"])
        self.assertEqual(self.q.get_job(first["id"])["state"], "failed")
        self.q.resume()
        self.assertIsNone(self.q._take())
        self.assertEqual(self.q.get_job(second["id"])["state"], "failed")

    def test_unavailable_asset_fails_closed(self):
        with self.assertRaises(FileNotFoundError):
            self.q.save_project(dict(**self.p, request_id=uid(), timeline=document(clip("video",asset=uid()))))
        self.assertNotIn("timeline", self.q.project(self.p["id"]))

    def test_music_settings_idempotency_and_revalidation(self):
        with self.assertRaises(ValueError):
            creator_music.settings(dict(seconds=True, prompt="Instrumental"))
        body = dict(request_id=uid(), **self.version, prompt="Original gentle piano", seconds=30, seed=4)
        self.q.music_enabled = True
        with patch.object(creator_music, "ready", return_value=True):
            job = self.q.soundtrack(body)
            self.assertEqual(self.q.soundtrack(body)["id"], job["id"])
            with self.assertRaises(Conflict):
                self.q.soundtrack({**body,"request_id":uid(),"seconds":60})
        with patch.object(creator_music, "ready", return_value=False):
            self.q._execute(self.q._take())
        self.assertEqual(self.q.get_job(job["id"])["state"], "failed")

    def test_insertion_does_not_overwrite_newer_edits(self):
        with self.q.transaction():
            for n in range(2):
                job = self.q._enqueue("video", dict(project_id=self.p["id"], title="Take"))
                job["output"] = dict(frames=49, fps=16, width=832, height=468, filename="take.mp4")
                self.q._finish(job, "completed")
                self.q._insert_result(job)
        p = self.q.project(self.p["id"])
        self.assertEqual([x["at"] for x in p["timeline"]["clips"]], [0, 74])
        with self.assertRaises(Conflict):
            self.q.export_timeline(dict(request_id=uid(), **self.version))
        self.assertEqual(self.q.project(p["id"])["timeline"],p["timeline"])

    def test_audio_waveform_and_path_validation(self):
        path = self.root / "input" / "sound.wav"
        with wave.open(str(path), "wb") as target:
            target.setparams((1,2,16000,0,"NONE","NONE"))
            target.writeframes(b"\x00\x40"*16000)
        data = self.q.audio_waveform(path.name)
        self.assertAlmostEqual(data["seconds"],1)
        self.assertGreater(max(data["peaks"]),.4)
        for bad in ("../sound.wav", "/sound.wav", "https://example.com/audio.wav", "bad.txt"):
            with self.assertRaises(ValueError):
                self.q.audio_waveform(bad)
        path.with_name("link.wav").symlink_to(path)
        with self.assertRaises(ValueError):
            self.q.audio_waveform("link.wav")

    def test_crossfade_mute_solo_tracks_and_export_snapshot(self):
        d = document(clip("music", file="A.wav", fadeOut=8), clip("music", 16, file="B.wav", fadeIn=8),
                     clip("voice", file="voice.wav"), clip("caption", text="Hello"),
                     music=dict(solo=True,gain=.75))
        p = self.q.save_project(dict(**self.p, request_id=uid(), timeline=d))
        body = dict(request_id=uid(), id=p["id"],version=p["version"],options={"resolution":1080})
        job = self.q.export_timeline(body)
        self.assertEqual(self.q.export_timeline(body)["id"],job["id"])
        spec = job["settings"]
        self.assertEqual(spec["length"],40)
        self.assertEqual([a["file"] for a in spec["edit"]["audio"]],["A.wav","B.wav"])
        self.assertEqual(spec["edit"]["audio"][0]["fade_out_ms"],333)
        self.assertEqual(spec["edit"]["audio"][1]["offset_ms"],667)
        self.assertEqual(spec["edit"]["captions"][0]["end_ms"],1000)

    def test_dissolve_and_resource_bounds(self):
        asset=uid()
        def resolve(key):
            return dict(id=asset,kind="video",state="completed",output=dict(frames=24,fps=24))
        a,b=clip("video",asset=asset),clip("video",18,asset=asset,dissolve=6)
        self.assertEqual(timeline.duration(timeline.validate(document(b,a),resolve)),42)
        for d in (document(a,{**b,"dissolve":5}),document(a,a),document({**a,"offset":1}),
                  document(clip("music",file="a.wav",gain=float("nan"))),
                  document(clip("title",duration=7201,text="Long")),
                  document(*(clip("audio",file="a.wav") for _ in range(241)))):
            with self.assertRaises(ValueError):
                timeline.validate(d,resolve)

    def test_long_edit_and_revision_persistence(self):
        clips = [clip("title",n*30,30,text=str(n)) for n in range(240)]
        p = self.q.save_project(dict(**self.p,request_id=uid(),timeline=document(*clips)))
        self.q.close()
        self.q=CreatorQueue(self.root,None,None,start=False)
        stored=self.q.project(p["id"])
        self.assertEqual(timeline.duration(stored["timeline"]),7200)
        self.assertEqual(len(json.loads(json.dumps(stored["timeline"]))["clips"]),240)

    def test_portable_edit_remaps_inputs_and_preserves_split_media(self):
        from gateway.server import project_receipt
        from PIL import Image
        input_dir=self.root/"input"
        shutil.copyfile(Path("docs/evidence/phase21-2/wan-a14b-managed.mp4"),input_dir/"coast.mp4")
        video=self.q.import_video(dict(**self.version,request_id=uid(),file="coast.mp4"))
        self.q._execute(self.q._take())
        self.assertEqual(self.q.get_job(video["id"])["state"], "completed")
        Image.new("RGBA",(24,24),(255,255,255,100)).save(input_dir/"brand.png")
        with wave.open(str(input_dir/"voice.wav"),"wb") as target:
            target.setparams((1,2,16000,0,"NONE","NONE"))
            target.writeframes(b"\x00\x10"*16000)
        d=document(clip("video",0,10,asset=video["id"]),clip("video",10,8,asset=video["id"],offset=8),
                   clip("voice",file="voice.wav"),clip("overlay",file="brand.png"),clip("title",text="Dawn"))
        p=self.q.save_project(dict(**self.p,request_id=uid(),timeline=d))
        body=dict(id=p["id"],version=p["version"])
        digest=transfer.export(self.q,body,prepare=True)["digest"]
        args=dict(digest=digest,seal=project_receipt(b"A"*32,"one",digest))
        name=transfer.export(self.q,{**body,**args})["filename"]
        (self.root.parent/"other").mkdir()
        destination=CreatorQueue(self.root.parent/"other"/"ComfyUI",None,None,start=False)
        self.addCleanup(destination.close)
        shutil.copyfile(self.root/"output"/name,destination.base/"input"/name)
        request=dict(**args,file=name,confirm=True)
        self.assertFalse(transfer.restore(destination,request,inspect=True)["existing"])
        restored=destination.project(transfer.restore(destination,request)["id"])
        clips=restored["timeline"]["clips"]
        self.assertEqual(clips[0]["asset"],clips[1]["asset"])
        self.assertNotEqual(clips[0]["asset"],video["id"])
        self.assertEqual(clips[1]["offset"],8)
        self.assertNotEqual(clips[2]["file"],"brand.png")
        self.assertNotEqual(clips[4]["file"],"voice.wav")
        self.assertTrue(transfer.restore(destination,request)["existing"])
        self.assertEqual(len(destination.snapshot()["jobs"]),1)

    def test_signed_edit_includes_latest_timeline_and_generated_audio_provenance(self):
        from gateway.server import project_receipt
        from coresome import creator_effects
        from hashlib import sha256
        original=Path("docs/evidence/phase21-2/wan-a14b-managed.mp4")
        shutil.copyfile(original,self.root/"input"/"coast.mp4")
        video=self.q.import_video(dict(**self.version,request_id=uid(),file="coast.mp4"))
        self.q._execute(self.q._take())
        self.assertEqual(self.q.get_job(video["id"])["state"],"completed")
        audio=[]
        with self.q.transaction():
            for kind,engine in (("music",creator_music),("effect",creator_effects)):
                settings=engine.settings(dict(prompt="Breeze",seconds=10,seed=481))
                job=self.q._enqueue(kind,dict(settings,project_id=self.p["id"]))
                filename=kind+".wav"
                with wave.open(str(self.root/"input"/filename),"wb") as target:
                    target.setparams((2,2,48000,0,"NONE","NONE"))
                    target.writeframes(b"\0"*1920000)
                job["output"]=dict(file=filename)
                self.q._finish(job,"completed")
                audio.append(clip("music" if kind=="music" else "ambience",file=filename))
        doc=document(clip("video",asset=video["id"]),*audio)
        p=self.q.save_project(dict(**self.p,request_id=uid(),timeline=doc))
        body=dict(id=p["id"],version=p["version"])
        job=self.q.export_timeline(dict(**body,request_id=uid()))
        self.q._execute(self.q._take())
        exported=self.q.get_job(job["id"])
        self.assertEqual(exported["state"],"completed",exported.get("error"))
        digest=transfer.export(self.q,body,prepare=True)["digest"]
        args=dict(digest=digest,seal=project_receipt(b"A"*32,"one",digest))
        name=transfer.export(self.q,{**body,**args})["filename"]
        (self.root.parent/"other").mkdir()
        destination=CreatorQueue(self.root.parent/"other"/"ComfyUI",None,None,start=False)
        self.addCleanup(destination.close)
        shutil.copyfile(self.root/"output"/name,destination.base/"input"/name)
        request=dict(**args,file=name,confirm=True)
        for change in (dict(seconds=2),dict(renderer="unsupported"),dict(seed=None),dict(file="../untrusted")):
            with (self.root/"output"/name).open("rb") as stream:
                manifest,total=transfer._read(stream,request)
                manifest["project"]["export_options"]["generated_audio"][0]["settings"].update(change)
                with self.assertRaises(ValueError):
                    transfer._restore(destination,stream,request,manifest,total,True)
        self.assertEqual(destination.snapshot()["jobs"],[])
        project=destination.project(transfer.restore(destination,request)["id"])
        self.assertIsNone(destination._take())
        self.assertFalse(destination.music_enabled)
        for kind in ("music","effect"):
            record,=[r for r in project["assets"] if r["kind"]==kind]
            self.assertEqual(record["settings"]["seed"],481)
            self.assertEqual(record["settings"]["prompt"],"Breeze")
            self.assertIn(record["output"]["file"],[c.get("file") for c in project["timeline"]["clips"]])
        actual=destination.outputs/project["assembly"]["output"]["filename"]
        self.assertEqual(sha256(actual.read_bytes()).digest(),
                         sha256((self.q.outputs/exported["output"]["filename"]).read_bytes()).digest())
        self.assertTrue(project["assembly_stale"])
