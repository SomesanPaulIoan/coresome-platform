"""Rehearse the two-host transfer scripts with a prior internal take and isolated directories."""
import base64
from contextlib import closing
import hashlib
import os
from pathlib import Path
import tempfile
import unittest
import uuid
import wave

from coresome import creator_portability as transfer
from coresome.creator_queue import CreatorQueue
from scripts.phase24_3 import portable

try:
    import av
    from PIL import Image
except ImportError:
    av = None


def checksum(data):
    return hashlib.sha256(data).hexdigest()


def uid():
    return str(uuid.uuid4())


class TransferWorkflow(unittest.TestCase):
    @unittest.skipUnless(av, "Requires PyAV and Pillow")
    def test_source_to_destination_program_with_audio_and_delivery(self):
        for program in (portable.PRODUCE, portable.PRELUDE+portable.PREPARE, portable.PRELUDE+portable.IMPORT):
            portable.script(program)
        with tempfile.TemporaryDirectory() as work:
            folder=Path(work)
            first=folder/"first"/"ComfyUI"
            second=folder/"second"/"ComfyUI"
            first.parent.mkdir()
            second.parent.mkdir()
            source=CreatorQueue(first,None,None,model=portable.SOURCE.renderer,start=False)
            tracks=[]
            for kind in ("narration","background"):
                name=kind+".wav"
                with wave.open(str(first/"input"/name),"wb") as track:
                    track.setparams((1,2,16000,0,"NONE","not compressed"))
                    track.writeframes(bytes(32000))
                tracks.append(dict(kind=kind,file=name,volume=.7,length_ms=1000))
            settings=dict(preset="landscape",audio=tracks,burn=True)
            scene=dict(id=uid(),title="Flight",visual_prompt="A tropical beach at sunrise",negative_prompt="aircraft",
                       caption="Morning",narration_text="First light",seed=184,length=49)
            project=source.save_project(dict(request_id=uid(),title="First Light",canvas={"aspect":"16:9"},
                                 scenes=[scene],export_options=settings))
            body=dict(id=project["id"],version=project["version"])
            source.generate_project(dict(request_id=uid(),**body))
            job=source._take()
            media=Path("docs/evidence/phase21-2/wan-a14b-managed.mp4")
            original=media.read_bytes()
            stage=source.staging/job["id"]
            stage.mkdir()
            with av.open(str(media)) as movie:
                for index, frame in enumerate(movie.decode(video=0)):
                    if index in (0,48):
                        frame.to_image().save(stage/("start-frame.png" if index==0 else "last-frame.png"))
            clip=source.outputs/"fresh.mp4"
            from coresome.creator_media import encode_mp4
            encode_mp4([(media,(832,480),49,16)],clip,(832,468),16,lambda:None)
            job["output"]=dict(filename=clip.name,start_frame_url="start",last_frame_url="last")
            source._finish(job,"completed")
            project=source._project(body["id"])
            caption=b"1\n00:00:00,000 --> 00:00:01,000\nMorning\n"
            for ext in ("srt","vtt"):
                (source.outputs/("final."+ext)).write_bytes(caption)
            (source.outputs/"final.mp4").write_bytes(original)
            with source.transaction():
                job=source._enqueue("assembly",dict(title=project["title"],clips=[],project_id=project["id"]))
                job["output"]=dict(filename="final.mp4",width=832,height=480,fps=16,frames=49,
                                   srt_url="present",vtt_url="present")
                source._finish(job,"completed")
                project["assembly_id"]=job["id"]
                source._save(project)
            body["version"]=source.project(project["id"])["version"]
            context=dict(closing=closing,transfer=transfer,Image=Image,base64=base64,ids=[],checksum=checksum,
                         PROJECT=body,LIMIT=portable.LIMIT,q=source,base=first)
            def exercise(program):
                records=[]
                exec(program,dict(context,emit=records.append))
                self.assertEqual(len(records),1)
                return records[0]
            prepared=exercise(portable.PREPARE)
            secret=os.urandom(32)
            digest=prepared["digest"]
            seal=portable.project_receipt(secret,portable.OWNER,digest)
            context.update(q=CreatorQueue(first,None,None,model=portable.SOURCE.renderer,start=False),
                           BODY=dict(**body,digest=digest,seal=seal))
            archive=exercise(portable.ARCHIVE)
            context.update(q=CreatorQueue(second,None,None,model=portable.DEST.renderer,start=False),
                           ARCHIVE=archive["archive"],OTHER=portable.project_receipt(secret,"other",digest),
                           BODY=dict(digest=digest,seal=seal,file="transfer.csproject",confirm=True),base=second,
                           EXPECTED=dict(archive_sha256=archive["archive_sha256"],renderer=portable.SOURCE.renderer,
                                 seed=184,clip_sha=checksum(clip.read_bytes()),delivery_sha=checksum(original),
                                 subtitle_sha=[checksum(caption)]*2))
            self.assertTrue(exercise(portable.IMPORT)["duplicate_reused"])


class TransferDeploymentTest(unittest.TestCase):
    def test_only_a_named_signed_video_scope_gets_the_transfer_controls(self):
        from coresome import creator_capabilities as caps
        from commercial.service import _portable_project_contract

        for scope in (*caps.VIDEO_SCOPES, caps.IMAGE_SCOPE):
            with self.subTest(model=scope.renderer):
                video = scope in caps.VIDEO_SCOPES
                contract = dict(template_id="comfyui-video" if video else "comfyui-image",
                                registry_digest=scope.registry_digest, gpu_count=scope.count,
                                gpu_model="NVIDIA GeForce " + scope.gpu, signature_required=True,
                                sbom_required=True, driver_min="580.178.04", driver_max_exclusive="581.0.0")
                spec = dict(template_qualification=contract, model_id=scope.model_id,
                            gpu_uuids=[str(i) for i in range(scope.count)], vcpus=scope.vcpus,
                            memory_mb=scope.memory_mb, image_id=scope.image_id,
                            model_cache_mounts=[dict(cache_id=k, revision=v) for k,v in scope.caches])
                selection = dict(host=scope.host, model=scope.model_id, gpu_count=scope.count)
                gate = dict(enabled=True, allow_account_ids=["owner"], profiles=[selection])

                def mark(settings, user="owner", scope_contract=contract):
                    return _portable_project_contract({"creator_portability":settings}, user,
                        scope.host, scope.model_id, scope.count, scope_contract)

                self.assertNotIn("creator_portability", caps.runtime_config(scope.host, spec))
                for invalid in [None, {}, {**gate, "enabled": False}, {**gate, "allow_account_ids": "owner"},
                                {**gate, "profiles": [{**selection, "host": "unknown"}]},
                                {**gate, "profiles": [{**selection, "gpu_count": 0}]}]:
                    self.assertIs(mark(invalid), contract)
                self.assertIs(mark(gate, "other"), contract)
                self.assertNotIn("creator_portability", mark(gate, scope_contract={**contract, "sbom_required":False}))
                spec["template_qualification"] = mark(gate)
                self.assertNotIn("creator_portability", contract)
                self.assertEqual(caps.runtime_config(scope.host, spec).get("creator_portability", False), video)
                spec["template_qualification"] = {**contract, "creator_portability":True}
                if not video:
                    self.assertNotIn("creator_portability", caps.runtime_config(scope.host, spec))
                for drift in [dict(image_id="wrong"), dict(model_cache_mounts=[]), dict(gpu_uuids=[])]:
                    self.assertEqual(caps.runtime_config(scope.host, {**spec, **drift}), {})
