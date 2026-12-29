"""Media and admission regressions. Real checkpoint runs live in scripts/phase27/."""
from contextlib import contextmanager
from dataclasses import replace
from fractions import Fraction
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import uuid
import wave

from coresome import creator_capabilities as caps, creator_enhancement as enhancement
from coresome import creator_inference as inference, creator_media as media, creator_timeline as timeline
from coresome import creator_portability as portable, model_cache
from coresome.creator_queue import CreatorQueue, Cancelled, Conflict


def uid():
    return str(uuid.uuid4())


def create_video(path, fps=16, size=(128, 72), count=8, variable=False):
    import av
    from PIL import Image, ImageDraw
    with av.open(str(path), "w", format="mp4") as movie:
        stream = movie.add_stream("libx264", rate=fps)
        stream.width, stream.height = size
        stream.pix_fmt = "yuv420p"
        stream.codec_context.thread_count = 1
        stream.codec_context.time_base = Fraction(1, fps*4)
        for i in range(count):
            image = Image.new("RGB",size,"#202030")
            ImageDraw.Draw(image).rectangle((i*3,12,i*3+12,27),fill="white")
            frame = av.VideoFrame.from_image(image)
            frame.pts = 4*i + int(variable and i == 2)
            frame.time_base = Fraction(1, fps*4)
            for packet in stream.encode(frame):
                movie.mux(packet)
        for packet in stream.encode():
            movie.mux(packet)


class Delivery(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)
        self.q = CreatorQueue(self.root/"ComfyUI", None, None, start=False)
        self.addCleanup(lambda:self.q.close())
        self.p = self.q.save_project(dict(title="Review", request_id=uid(), scenes=[dict(id=uid())]))
        self.profile = enhancement.candidates(caps.AUDIO_IMAGES)[0]
        self.options = dict(profile=self.profile.key, mode="combined", preset="project", quality="balanced",
                            burn=True, resolution=720, fps=60, preview=False)

    def body(self, **changes):
        return dict(id=self.p["id"],version=self.p["version"],request_id=uid(),**changes)

    def load(self, **kwargs):
        name = "input-"+uid()+".mp4"
        create_video(self.q.base/"input"/name, **kwargs)
        item = self.q.import_video(self.body(file=name))
        self.q._execute(self.q._take())
        return self.q.get_job(item["id"])

    def settings(self, job, **options):
        return enhancement.plan(self.p, self.q.get_job, "Master",
            {**self.options, "asset":job["id"], **options}, self.profile, self.q._native_canvas)

    def test_only_exact_profile_and_opt_in(self):
        self.assertIsNone(self.q.snapshot()["enhancement"])
        with self.assertRaisesRegex(ValueError,"qualified"):
            self.q.export_timeline(self.body(options=self.options))
        with self.assertRaises(ValueError):
            self.q.export_timeline(self.body(options={"interpolate":True}))
        self.assertEqual(len(enhancement.candidates(caps.AUDIO_IMAGES)),5)
        scope = next(iter(caps.AUDIO_IMAGES))
        with patch.object(enhancement,"QUALIFIED",{self.profile}):
            self.assertIsNone(enhancement.admitted(scope, "wrong"))
            self.assertEqual(enhancement.admitted(scope,caps.AUDIO_IMAGES[scope]),self.profile)
            self.assertIsNone(enhancement.runtime(self.profile.key,self.profile.renderer))

    def test_enhancement_grant_is_atomic_with_cache_contract(self):
        scope = next(iter(caps.AUDIO_IMAGES))
        image = next(image for image, registry in scope.runtime_images if registry == self.profile.image)
        config = dict(creator_editor=dict(release=caps.EDITOR_RELEASE, allow_account_ids=["owner"],
            profiles=[dict(host=scope.host,model=scope.model_id,gpu_count=scope.count)],
            enhancement_profiles=[self.profile.key]))
        contract = dict(template_id="comfyui-video", gpu_count=scope.count, driver_min="580.178.04",
                        driver_max_exclusive="581.0.0", signature_required=True, sbom_required=True,
                        image_digest=image, registry_digest=self.profile.image,
                        gpu_model="NVIDIA GeForce "+scope.gpu, cache_revisions=dict(scope.caches))
        def grant(account, data):
            return caps.editor_contract(config,account,scope.host,scope.model_id,scope.count,data)
        self.assertNotIn("creator_enhancement", grant("owner",contract))
        with patch.object(enhancement, "QUALIFIED", {self.profile}):
            self.assertIs(grant("other",contract), contract)
            enabled = grant("owner",contract)
            self.assertEqual(enabled["creator_enhancement"], self.profile.key)
            self.assertNotIn("creator_enhancement", contract)
            for name,pin in enhancement.PINS.items():
                self.assertEqual(enabled["cache_revisions"][name],pin[1])
                wrong = dict(contract,cache_revisions={**dict(scope.caches),name:"unexpected"})
                self.assertIs(grant("owner",wrong), wrong)
            mounts = [dict(cache_id=k,revision=v) for k,v in enabled["cache_revisions"].items()]
            spec = dict(template_qualification=enabled,model_id=scope.model_id,image_id=image,
                        gpu_uuids=list(range(scope.count)),memory_mb=scope.memory_mb,vcpus=scope.vcpus,
                        model_cache_mounts=mounts)
            self.assertEqual(caps.runtime_config(scope.host,spec)["creator_enhancement"], self.profile.key)
            self.assertNotIn("creator_enhancement",caps.runtime_config(scope.host,dict(spec,model_cache_mounts=mounts[:-1])))

    def test_profile_recipe_changes_invalidate_dispatch_and_reuse(self):
        for bad in (dict(lanes=9),dict(tile=1024),dict(max_seconds=31),dict(rates=(120,)),dict(precision="invalid"),
                    dict(presets=("unknown",)),dict(inputs=(29.97,)),dict(edges=(4320,))):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                replace(self.profile, **bad)
        job = self.load()
        saved = self.settings(job)
        enhancement.check_dispatch(saved,self.q.get_job,self.profile)
        for different in (replace(self.profile,tile=128),replace(self.profile,image="different")):
            self.assertNotEqual(different.key,self.profile.key)
            with self.assertRaises(ValueError):
                enhancement.check_dispatch(saved,self.q.get_job,different)
        saved["edit"]["max_mbps"] = 1024
        with self.assertRaises(ValueError):
            enhancement.check_dispatch(saved,self.q.get_job,self.profile)

    def test_integrity_and_workspace_boundary(self):
        for key,pin in enhancement.PINS.items():
            raw = json.loads((Path("models/candidates")/(key+".json")).read_text())
            self.assertEqual(model_cache.validate_manifest(raw,budget_bytes=32*2**20)["revision"],pin[1])
            self.assertEqual(raw["files"][0]["sha256"],pin[4])
            target = self.root/pin[2]
            target.write_bytes(b"unexpected checkpoint")
            with self.assertRaisesRegex(ValueError,"verification"):
                inference.verified(self.root,pin)
        secret = self.root/"outside"
        secret.write_bytes(b"not media")
        (self.q.outputs/"link.mp4").symlink_to(secret)
        with self.assertRaises(OSError):
            enhancement.content_hash(self.q.outputs,"link.mp4",lambda:None)
        with self.assertRaises(ValueError):
            enhancement.content_hash(self.q.outputs,"../outside.mp4",lambda:None)

    def test_rational_clock_and_exclusive_out(self):
        for src, dst in ((16,30),(16,60),(24,60),(25,60),(16,25),(24,50)):
            clip=dict(offset=2,duration=src,speed=1)
            times=[timeline.position(clip,dict(fps=src,frames=100),Fraction(i*src,dst),src) for i in range(dst)]
            self.assertEqual([n+p for n,p in times],[min(Fraction(2)+Fraction(i*src,dst),src+1) for i in range(dst)])
            self.assertEqual(times[-1], (src+1, 0))
            self.assertNotEqual(times[1][1],0)
        self.assertEqual(timeline.position(dict(clip,speed=0),dict(fps=24,frames=100),Fraction(19,5),16),(2,0))

    def test_cut_protection_and_trim(self):
        from PIL import Image
        a,b = [Image.new("RGB",(128,72),c) for c in ("#ff0000","#0000ff")]
        class Reader:
            def frame(self, i, check):
                return [a,b][i]
        class Guard:
            motion=True
            spatial=False
            metrics={"cut_holds":0}
            def render(self,*args):
                raise AssertionError("Motion model crossed a cut")
        engine=Guard()
        for duration in (1,2):
            layer=timeline.enhanced_layer(Reader(),dict(offset=0,speed=1,duration=duration),
                  dict(frames=2,fps=16),Fraction(1,2),16,engine,lambda:None)
            self.assertIs(layer,a)
        self.assertEqual(engine.metrics["cut_holds"],1)

    def test_source_validation_and_vfr_rejection(self):
        for fps in (16,24,25,30):
            job=self.load(fps=fps)
            self.assertEqual(job["state"],"completed")
            settings=self.settings(job)
            self.assertEqual(settings["length"],round(Fraction(8*60,fps)))
        bad=self.load(variable=True)
        self.assertEqual(bad["state"],"failed")
        self.assertNotIn("output",bad)

    def test_bad_options_cross_workspace_and_changed_source(self):
        job=self.load()
        for bad in (dict(profile="unqualified"),dict(fps=59),dict(fps=True),dict(mode="restore"),
                    dict(quality="unknown"),dict(preview=1),dict(resolution=0),dict(fps=0),
                    dict(path="/outside"),dict(device="cuda:7")):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                self.settings(job,**bad)
        with self.assertRaises(FileNotFoundError):
            self.settings(job,asset=uid())
        s=self.settings(job)
        with self.assertRaises(ValueError):
            enhancement.check_dispatch(s,self.q.get_job,None)
        s["sources"][job["id"]]["fps"]=24
        with self.assertRaises(ValueError):
            enhancement.check_dispatch(s,self.q.get_job,self.profile)

    def test_memory_disk_and_denied_modes(self):
        names=["NVIDIA GeForce "+self.profile.gpu]*self.profile.count
        with self.assertRaisesRegex(ValueError,"memory"):
            enhancement.validate_device(self.profile,names,1)
        with self.assertRaisesRegex(ValueError,"configuration"):
            enhancement.validate_device(self.profile,names+names,20000)
        with patch("coresome.creator_queue.shutil.disk_usage") as disk:
            disk.return_value.free=0
            disk.return_value.total=1<<30
            with self.assertRaisesRegex(ValueError,"headroom"):
                self.q._outstanding(1)

    def test_actual_mp4_profiles_pts_audio_and_captions(self):
        import av
        from PIL import Image
        with wave.open(str(self.q.base/"input"/"test.wav"),"wb") as file:
            file.setparams((1,2,48000,0,"NONE","NONE"))
            file.writeframes(b"\x00\x10"*48000)
        for edge, fps, aspect in ((720,24,"square"),(1080,25,"landscape"),(1440,50,"vertical"),
                                  (2160,60,"landscape"),(2160,60,"vertical")):
            shot=self.load()
            s=self.settings(shot,resolution=edge,fps=fps)
            size=(s["output_width"],s["output_height"])
            if aspect=="vertical":
                size=size[::-1]
            if aspect=="square":
                size=(edge,edge)
            # Exercise the actual compositor and encoder independent of model availability.
            s.update(output_width=size[0],output_height=size[1],length=3)
            s["layers"].append(dict(id=uid(),track="caption",text="Test",at=0,duration=8,fadeIn=0,fadeOut=0,
                                  opacity=1,x=50,y=75,size=8,align="center",color="#ffffff"))
            s["edit"].update(audio=[dict(file="test.wav",kind="background",volume=.5,offset_ms=0,trim_ms=0,
                                       length_ms=300,fade_in_ms=0,fade_out_ms=0)])
            s["edit"].pop("provenance")
            frames=timeline.composite(s,self.q.base,self.q.outputs,lambda:None)
            path=self.root/f"{edge}-{aspect}.mp4"
            result=media.encode_mp4([],path,size,fps,lambda:None,edit=s["edit"],audio_root=self.q.base,composition=(3,frames))
            self.assertEqual(result["frames"],3)
            with av.open(str(path)) as movie:
                audio=movie.streams.audio[0]
                self.assertLessEqual(abs(audio.duration*audio.time_base-Fraction(3,fps)),Fraction(1,fps))
                for i,frame in enumerate(movie.decode(video=0)):
                    self.assertEqual(frame.pts*frame.time_base,Fraction(i,fps))
                    self.assertEqual((frame.width,frame.height),size)
                    self.assertGreater(frame.to_image().crop((0,size[1]*.6,size[0],size[1])).getextrema()[0][1],200)

    def test_bounded_parallel_order_and_drain(self):
        import hashlib
        import threading
        job = self.load()
        s = self.settings(job)
        s.update(output_width=128,output_height=72)
        def run(count):
            frames = timeline.ordered_frames(s,self.q.base,self.q.outputs,lambda:None,[None]*count)
            return [hashlib.sha256(frame.to_ndarray().tobytes()).digest() for frame in frames]
        serial = run(1)
        self.assertEqual(len(serial), 30)
        self.assertEqual(serial, run(4))
        self.assertEqual(serial, run(5))
        stream = timeline.ordered_frames(s,self.q.base,self.q.outputs,lambda:None,[None]*4)
        next(stream)
        stream.close()
        self.assertFalse(any(t.name.startswith("studio-frame") for t in threading.enumerate()))
        with self.assertRaises(ValueError):
            run(6)

    def test_queued_cancel_duplicate_and_recovery(self):
        source=self.load()
        original=(self.q.outputs/source["output"]["filename"]).read_bytes()
        body=self.body(options=dict(self.options,asset=source["id"]))
        with patch.object(self.q,"_enhancement_profile",return_value=self.profile):
            job=self.q.export_timeline(body)
            self.assertEqual(self.q.export_timeline(body)["id"],job["id"])
            with self.assertRaises(Conflict):
                self.q.export_timeline(dict(body,title="Changed"))
            self.q.cancel(job["id"])
            self.assertEqual(self.q.get_job(job["id"])["state"],"cancelled")
            second=self.q.export_timeline(dict(body,request_id=uid()))
            self.q._take()
            stage=self.q.staging/second["id"]
            stage.mkdir()
            (stage/"encoding.mp4").write_bytes(b"partial")
            (stage/"unrelated").write_bytes(b"keep")
            self.q.export_timeline(dict(body,request_id=uid()))
        base=self.q.base
        self.q.close()
        self.q=CreatorQueue(base,None,None,start=False)
        self.assertTrue(self.q.snapshot()["paused"])
        self.assertEqual(self.q.get_job(second["id"])["state"],"failed")
        self.assertFalse((stage/"encoding.mp4").exists())
        self.assertTrue((stage/"unrelated").exists())
        self.assertEqual((self.q.outputs/source["output"]["filename"]).read_bytes(),original)

    def test_failed_model_cancel_and_encoder_do_not_publish(self):
        source=self.load()
        with patch.object(self.q,"_enhancement_profile",return_value=self.profile):
            for error in (Cancelled(),ValueError("Load failed"),RuntimeError("Encoder failed")):
                job=self.q.export_timeline(self.body(options=dict(self.options,asset=source["id"])))
                @contextmanager
                def simulate(*args):
                    if not isinstance(error,RuntimeError):
                        raise error
                    yield None
                with patch.object(self.q,"_enhancement_worker",simulate), patch.object(media,"encode_mp4",side_effect=error):
                    self.q._execute(self.q._take())
                result=self.q.get_job(job["id"])
                self.assertEqual(result["state"],"cancelled" if isinstance(error,Cancelled) else "failed")
                self.assertNotIn("output",result)
                self.assertFalse((self.q.staging/job["id"]/"encoding.mp4").exists())
                self.assertEqual(len(list(self.q.outputs.iterdir())),1)


class QualificationBilling(unittest.TestCase):
    def test_require_closed_usage_or_a_proven_zero_charge_failure(self):
        from scripts.phase27.reconcile import closed
        trial = dict(trial=1,qa="a",model="RTX 4080 Series",gpu_count=1,status="TERMINATED",
                     open_intervals=0,ready_intervals=1,ready_seconds=10,internal_credit_usd=.01,
                     intervals=[dict(stop=10,billed=1)])
        failed = dict(trial,trial=2,status="FAILED",ready_intervals=0,ready_seconds=0,
                      internal_credit_usd=0,intervals=[])
        self.assertEqual(closed([trial,failed])[0], [trial])
        for invalid in (dict(trial,open_intervals=1),dict(trial,intervals=[dict(stop=None,billed=1)]),
                        dict(trial,intervals=[dict(stop=10,billed=0)]),dict(trial,status="READY")):
            with self.subTest(row=invalid), self.assertRaises(AssertionError):
                closed([invalid])
        for invalid in (dict(failed,internal_credit_usd=.01),dict(failed,ready_intervals=1),
                        dict(failed,trial=1),dict(failed,intervals=trial["intervals"])):
            with self.subTest(row=invalid), self.assertRaises(AssertionError):
                closed([trial, invalid])
