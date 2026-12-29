import shutil
import tempfile
import unittest
import uuid
from pathlib import Path

from PIL import Image
from coresome import creator_capabilities as caps, creator_timeline as tl, creator_wan_i2v
from coresome.creator_queue import Conflict, CreatorQueue


def uid():
    return str(uuid.uuid4())


class Handoff(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.q = CreatorQueue(Path(temp.name)/"ComfyUI", None, None, model=caps.A14B,
                            models=(caps.A14B, creator_wan_i2v.MODEL, caps.WAN), start=False)
        self.addCleanup(self.q.close)
        self.project = self.q.save_project(dict(request_id=uid(),title="Snow",scenes=[dict(id=uid())]))
        self.source = self.q._enqueue("video", dict(title="Ridge",renderer=caps.A14B,
            width=1280,height=720,project_id=self.project["id"]))
        self.source["output"]=dict(width=1280,height=720,fps=16,frames=49,filename="take.mp4")
        self.q._finish(self.source,"completed")
        self.q._insert_result(self.source)
        self.project = self.q.project(self.project["id"])
        clip = self.project["timeline"]["clips"][0]
        self.body = dict(request_id=uid(),project_id=self.project["id"],version=self.project["version"],
            prompt="Snowy mountain",aspect="16:9",length=49,renderer=creator_wan_i2v.MODEL,
            continue_from=self.source["id"],after=clip["id"],place="insert",
            handoff=dict(point="last",index=48,convert=True))

    def test_explicit_conversion_and_no_text_fallback(self):
        for spec in (None, {}, dict(point="last",index=True), dict(point="last",index=47,convert=True),
                     dict(point="last",index=48,convert=1),dict(point="last",index=48)):
            with self.assertRaises(ValueError):
                self.q.submit(dict(self.body, handoff=spec))
        with self.assertRaises(ValueError):
            self.q.submit(dict(self.body, renderer=caps.A14B))
        with self.assertRaises(ValueError):
            self.q.submit(dict(self.body, renderer=creator_wan_i2v.MODEL, aspect="16:9 HD"))
        job=self.q.submit(self.body)
        self.assertEqual(self.q.submit(self.body)["id"], job["id"])
        self.assertTrue(job["settings"]["handoff"]["converted"])
        self.assertEqual(job["settings"]["handoff"]["source_native"],[1280,720])
        self.assertEqual(job["settings"]["fit"],"fit")
        self.assertEqual(self.q.project(self.project["id"])["timeline"],self.project["timeline"])

    def test_conditioned_intent_cannot_dispatch_text_even_after_reload(self):
        for model in (caps.A14B, caps.WAN):
            with self.assertRaisesRegex(ValueError, "exactly one"):
                self.q.submit(dict(request_id=uid(), prompt="Glide", renderer=model, conditioning_required=True,
                                   aspect="16:9", length=49))
        for settings in (dict(renderer=caps.WAN, conditioning_required=True),
                         dict(renderer=caps.WAN, handoff={"point":"last"}),
                         dict(renderer=caps.A14B, continue_from=self.source["id"]),
                         dict(renderer=caps.A14B, reference=uid())):
            with self.assertRaisesRegex(ValueError, "reference"):
                self.q._generate(dict(id=uid(),settings=settings), None)

    def test_import_never_claims_original_generation_resolution(self):
        job=self.q.submit(dict(self.body, conditioning_required=True))
        self.assertTrue(job["settings"]["conditioning_required"])
        settings = job["settings"]
        self.q._handoff(dict(self.source, kind="import"),settings,self.body["handoff"],None,None)
        self.assertIsNone(settings["handoff"]["source_native"])
        self.assertEqual(settings["handoff"]["source_media"],[1280,720])

    def test_portable_generation_keeps_trusted_native_dimensions(self):
        src=dict(kind="import",state="completed",settings=dict(width=832,height=468),
                 output=dict(width=832,height=468,fps=16,frames=49,start_frame_url="first",last_frame_url="last"),
                 original_settings=dict(width=832,height=480,aspect="16:9"))
        self.assertEqual(self.q._asset_summary(src)["native_canvas"],[832,480])
        settings=caps.studio_resolution(dict(aspect="16:9",length=49),creator_wan_i2v.MODEL)
        self.q._handoff(src,settings,dict(point="last",index=48),None,None)
        self.assertFalse(settings["handoff"]["converted"])
        del src["output"]["last_frame_url"]
        self.assertIsNone(self.q._native_canvas(src))

    def test_all_qualified_presets_and_durations(self):
        for scope in (*caps.PRO_WORKSPACES, *caps.ESSENTIAL_16, caps.ESSENTIAL_4090):
            device = scope.gpu if scope in caps.ESSENTIAL_16 else None
            def cases(renderer):
                profile = caps.model_controls(scope.renderer,renderer,device=device)
                for preset in profile["presets"]:
                    row = next(x for x in profile["native_sizes"] if x["size"]==preset["native"])
                    for count in row["frames"]:
                        yield caps.studio_resolution(dict(aspect=preset["id"],length=count),renderer,device=device)

            models=(scope.renderer, *caps.SWITCHING_RELEASES.get(scope, ()))
            for renderer in models:
                for old in cases(renderer):
                    count=old["length"]
                    src=dict(kind="video",state="completed",settings=old,output=dict(
                        width=old["output_width"],height=old["output_height"],fps=old["fps"],frames=count))
                    for target in models:
                        if not caps.model_controls(scope.renderer,target,device=device)["image_conditioning"]:
                            continue
                        for settings in cases(target):
                            spec=dict(point="last",index=count-1)
                            convert=any(old[k]!=settings[k] for k in ("width","height","output_width","output_height"))
                            if convert:
                                with self.assertRaises(Conflict):
                                    self.q._handoff(src,settings,spec,None,None)
                            self.q._handoff(src,settings,dict(spec,convert=convert),None,None)
                            self.assertEqual(settings["handoff"]["converted"],convert)

    def test_trim_rate_speed_and_freeze(self):
        for speed in (0,.5,1,1.5,2,4):
            anchor = dict(asset=self.source["id"],offset=3.5,speed=speed,duration=15)
            for point,local in (("first",0),("last",14),("playhead",7)):
                spec = dict(point=point,local=local,index=int(3.5+local*16*speed/24),convert=True)
                settings = caps.studio_resolution(dict(aspect="16:9",length=49),caps.WAN)
                self.q._handoff(self.source,settings,spec,anchor,24)
                with self.assertRaises(Conflict):
                    self.q._handoff(self.source,settings,dict(spec,index=spec["index"]+1),anchor,24)

    def test_visible_reference_keeps_all_four_edges(self):
        for size in ((1280,720),(480,832),(512,512)):
            image=Image.new("RGB",size,"white")
            settings=dict(width=832,height=480,output_width=832,output_height=468,fit="fit",framing="contain")
            fitted=tl.prepare_reference(image,settings)
            self.assertEqual(fitted.size,(832,480))
            x,y,r,b=fitted.getbbox()
            self.assertGreaterEqual(y,6)
            self.assertLessEqual(b,474)
            self.assertAlmostEqual((r-x)/(b-y),size[0]/size[1],delta=.005)

    def test_decoded_frame_and_workspace_boundary(self):
        import av
        path = self.q.outputs/"take.mp4"
        shutil.copyfile("docs/evidence/phase21-2/wan-a14b-managed.mp4",path)
        with av.open(str(path)) as movie:
            track=movie.streams.video[0]
            self.source["output"].update(width=track.width,height=track.height,frames=track.frames,fps=int(track.average_rate))
            expected=next(f for i,f in enumerate(movie.decode(video=0)) if i==12).to_image()
        self.q._put(self.source)
        with self.q.open_media(self.source["id"],"frame-12")[0] as f:
            self.assertEqual(Image.open(f).tobytes(),expected.tobytes())
        with self.assertRaises(FileNotFoundError):
            self.q.open_media(uid(),"frame-12")
        with self.assertRaises(FileNotFoundError):
            self.q.open_media(self.source["id"],"frame-../")
        with self.assertRaises(ValueError):
            with self.q.open_media(self.source["id"],"frame-99999")[0]:
                pass
        self.assertEqual(list(self.q.staging.iterdir()),[])

    def test_occupied_range_and_changed_source(self):
        job=self.q.submit(self.body)
        self.q._insert_result(self.source)
        job["output"]=dict(width=832,height=468,fps=16,frames=49,filename="next.mp4")
        self.q._finish(job,"completed")
        self.q._insert_result(job)
        clips=self.q.project(self.project["id"])["timeline"]["clips"]
        self.assertEqual([x["at"] for x in clips],[0,49,98])
        self.assertEqual([x["asset"] for x in clips],[self.source["id"],job["id"],self.source["id"]])
        job["settings"]["anchor_edit"]["offset"]=7
        with self.assertRaises(Conflict):
            self.q._insert_result(job)
