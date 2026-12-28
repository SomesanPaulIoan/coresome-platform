"""Filesystem isolation and compatibility checks. No scheduler, funding or hardware."""
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import tempfile
import unittest
import uuid
import wave
from unittest.mock import patch

from coresome import creator_capabilities as caps, creator_portability as transfer, creator_wan_i2v
from coresome.creator_queue import CreatorQueue
from gateway.server import project_receipt

try:
    import av
    from PIL import Image
except ImportError:
    av = None


def uid():
    return str(uuid.uuid4())


class PortableTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.key = os.urandom(32)
        self.source = self.open("source", caps.A14B)
        self.target = self.open("target", creator_wan_i2v.MODEL)

    def open(self, name, model):
        (self.root / name).mkdir()
        obj = CreatorQueue(self.root / name / "ComfyUI", None, None, model=model, start=False)
        self.addCleanup(obj.close)
        return obj

    def project(self, length=49):
        return self.source.save_project({
            "request_id":uid(), "title":"First light", "visual_guide":"Warm sunrise",
            "canvas":{"aspect":"custom","width":832,"height":480, "length":length},
            "scenes":[{"id":uid(),"title":"Cove","visual_prompt":"Coast","negative_prompt":"drone",
                       "length":length, "seed":100,"narration_text":"A sheltered bay", "caption":"Morning"}],
        })

    def deliver(self, p):
        request = dict(id=p["id"],version=p["version"])
        receipt = transfer.export(self.source,request,prepare=True)
        body = dict(digest=receipt["digest"],seal=project_receipt(self.key,"one",receipt["digest"]))
        filename = transfer.export(self.source,{**request, **body})["filename"]
        self.assertEqual(transfer.export(self.source,{**request, **body})["filename"],filename)
        path = self.target.base / "input" / filename
        shutil.copyfile(self.source.base / "output" / filename,path)
        return path,{**body, "file":filename, "confirm":True}

    def test_owner_binding_traversal_corruption_and_replay(self):
        path,body=self.deliver(self.project())
        for change in ({"file":"../"+path.name}, {"confirm":False},
                       {"seal":project_receipt(self.key,"two",body["digest"])}, {"digest":"f"*64}):
            with self.assertRaises(ValueError):
                transfer.restore(self.target,{**body, **change})
        original=path.read_bytes()
        for bad in (original[:-1],original+b"extra",original[:-2]+b"xx"):
            path.write_bytes(bad)
            with self.assertRaises(ValueError):
                transfer.restore(self.target,body)
        self.assertEqual(self.target.snapshot()["projects"],[])
        path.write_bytes(original)
        self.assertTrue(transfer.restore(self.target,body,inspect=True)["notices"])
        with patch.object(self.target,"_workspace_space",side_effect=ValueError("quota")):
            with self.assertRaisesRegex(ValueError,"quota"):
                transfer.restore(self.target,body)
        project = transfer.restore(self.target,body)
        self.assertEqual(transfer.restore(self.target,body),{"id":project["id"],"existing":True})
        with patch.object(self.target, "_workspace_space", side_effect=ValueError("quota")):
            self.assertTrue(transfer.restore(self.target, body, inspect=True)["existing"])
            self.assertTrue(transfer.restore(self.target, body)["existing"])
        self.assertEqual(len(self.target.snapshot()["projects"]),1)
        self.assertEqual(self.target.snapshot()["jobs"],[])
        target=self.target.project(project["id"])
        self.assertEqual(target["scenes"][0]["reference_strategy"],"upload")
        for key in ("seed","caption","visual_prompt","narration_text","negative_prompt"):
            self.assertTrue(target["scenes"][0][key])
        link=path.with_name("link.csproject")
        link.symlink_to(path)
        with self.assertRaises(OSError):
            transfer.restore(self.target,{**body,"file":link.name})

    def test_archive_budget_streams_the_boundary_and_rejects_an_extra_byte(self):
        # Sparse payloads exercise the archive reader, not the media decoders.
        path, body = self.deliver(self.project())
        with path.open("rb") as stream:
            manifest, _ = transfer._read(stream, body)
        size = transfer.media.MAX_MEDIA_BYTES
        sha = hashlib.sha256()
        block = bytes(transfer.CHUNK)
        for _ in range(size // len(block)):
            sha.update(block)
        clip = dict(kind="clip", size=size, sha256=sha.hexdigest())
        self.assertEqual(size * 4, transfer.LIMIT)
        for extra in (False, True):
            manifest["files"] = [clip] * 4 + ([{**clip, "size":1}] if extra else [])
            raw = json.dumps(manifest).encode()
            digest = hashlib.sha256(raw).hexdigest()
            seal = project_receipt(self.key, "one", digest)
            query = dict(digest=digest, seal=seal)
            with path.open("wb") as stream:
                stream.write(transfer.HEADER.pack(transfer.MAGIC, digest.encode(), seal.encode(), len(raw)))
                stream.write(raw)
                stream.truncate(stream.tell() + transfer.LIMIT + int(extra))
            with path.open("rb") as stream:
                if extra:
                    with self.assertRaisesRegex(ValueError, "media budget"):
                        transfer._read(stream, query)
                else:
                    self.assertEqual(transfer._read(stream, query)[1], transfer.LIMIT)

    def test_twenty_percent_headroom_and_pending_jobs_are_charged_at_import(self):
        from types import SimpleNamespace
        from coresome.creator_queue import WORKING_BYTES
        _, body = self.deliver(self.project())
        size = transfer.restore(self.target, body, inspect=True)["bytes"]
        disk = SimpleNamespace(total=10 * WORKING_BYTES, free=2 * WORKING_BYTES + size)
        with patch("coresome.creator_queue.shutil.disk_usage", return_value=disk):
            self.assertEqual(transfer.restore(self.target, body, inspect=True)["bytes"], size)
            disk.free -= 1
            with self.assertRaisesRegex(ValueError, "20%"):
                transfer.restore(self.target, body)
            self.assertFalse(self.target.snapshot()["projects"])
            disk.free += 1
            self.target._workspace_space(size, include_queue=True)
            result = transfer.restore(self.target, body)
            self.assertFalse(result["existing"])
        project = self.project()
        self.source.generate_project(dict(request_id=uid(), id=project["id"], version=project["version"]))
        disk.free = 3 * WORKING_BYTES - 1
        with patch("coresome.creator_queue.shutil.disk_usage", return_value=disk):
            self.source._workspace_space(0)
            with self.assertRaisesRegex(ValueError, "20%"):
                self.source._workspace_space(0, include_queue=True)
            disk.free += 1
            self.source._workspace_space(0, include_queue=True)

    def test_atomic_export_interruption_retry_and_collision(self):
        project = self.project()
        query = dict(id=project["id"], version=project["version"])
        digest = transfer.export(self.source, query, prepare=True)["digest"]
        query.update(digest=digest, seal=project_receipt(self.key, "one", digest))
        path = self.source.base / "output" / f"project-{digest}.csproject"
        with patch.object(transfer.os, "link", side_effect=InterruptedError):
            with self.assertRaises(InterruptedError):
                transfer.export(self.source, query)
        self.assertFalse(path.exists())
        self.assertEqual(transfer.export(self.source, query)["filename"], path.name)
        path.write_bytes(b"other content")
        with self.assertRaises(ValueError):
            transfer.export(self.source, query)
        self.assertEqual(path.read_bytes(), b"other content")

    def test_invalid_scene_and_audio_metadata_do_not_stage_files(self):
        path, body = self.deliver(self.project())
        with path.open("rb") as stream:
            manifest, total = transfer._read(stream, body)
            for invalid in ({"export_options": ["audio"]}, {"export_options": {"audio": [{}]}},
                            {"scenes": [{"id": uid()}]}):
                project = {**manifest["project"], **invalid}
                with self.assertRaises(ValueError):
                    transfer._restore(self.target, stream, body, {**manifest, "project": project}, total, True)
        self.assertFalse(self.target.snapshot()["projects"])

    def test_incompatible_native_duration_fails_without_modifying_destination(self):
        _,body=self.deliver(self.project(121))
        with self.assertRaises(ValueError):
            transfer.restore(self.target,body,inspect=True)
        self.assertFalse(self.target.snapshot()["projects"])

    def test_only_new_scene_default_can_change_during_import(self):
        project = self.project()
        project["canvas"]["length"] = 81
        saved = self.source.save_project(dict(project, request_id=uid()))
        _, body = self.deliver(saved)
        review = transfer.restore(self.target, body, inspect=True)
        self.assertIn("New scenes default to 49 frames here instead of 81.", " ".join(review["notices"]))
        self.assertFalse(self.target.snapshot()["projects"])
        restored = self.target.project(transfer.restore(self.target, body)["id"])
        self.assertEqual(restored["canvas"], dict(saved["canvas"], length=49))
        self.assertEqual(restored["scenes"][0]["length"], 49)
        self.assertEqual(self.source.project(saved["id"])["canvas"]["length"], 81)

    def test_script_edit_keeps_new_and_verified_legacy_video_without_requeue(self):
        for legacy in (False, True):
            project = self.project()
            def generate(p):
                return self.source.generate_project(dict(request_id=uid(), id=p["id"], version=p["version"]))
            generate(project)
            job = self.source._take()
            saved = self.source._project(project["id"])
            if legacy:
                job["settings"]["revision"] = self.source._revision(saved, saved["scenes"][0], None, legacy=True)
            self.source._finish(job, "completed")
            self.assertFalse(self.source.project(saved["id"])["scenes"][0]["stale"])
            saved["scenes"][0]["narration_text"] = "New voiceover"
            updated = self.source.save_project(dict(saved, request_id=uid()))
            self.assertFalse(self.source.project(saved["id"])["scenes"][0]["stale"])
            self.assertEqual(generate(updated)["jobs"], [])
            updated["scenes"][0]["camera"] = "Rise above the trees"
            self.source.save_project(dict(updated, request_id=uid()))
            self.assertTrue(self.source.project(saved["id"])["scenes"][0]["stale"])

    @unittest.skipUnless(av,"PyAV and Pillow are required for full media testing")
    def test_qualified_sample_survives_t2v_to_i2v_and_extension_without_generation(self):
        p=self.project()
        self.source.generate_project(dict(request_id=uid(),id=p["id"],version=p["version"]))
        job=self.source._take()
        sample=Path(__file__).resolve().parents[1]/"docs/evidence/phase21-2/wan-a14b-managed.mp4"
        shutil.copyfile(sample,self.source.outputs/"source.mp4")
        stage=self.source.staging/job["id"]
        stage.mkdir()
        with av.open(str(sample)) as video:
            for index,frame in enumerate(video.decode(video=0)):
                if index in (0,48):
                    frame.to_image().save(stage/("start-frame.png" if index==0 else "last-frame.png"))
        job["output"]=dict(filename="source.mp4",start_frame_url="start",last_frame_url="last")
        self.source._finish(job,"completed")
        path,body=self.deliver(self.source.project(p["id"]))
        original=path.read_bytes()
        path.write_bytes(original[:-1]+bytes([original[-1]^255]))
        with self.assertRaisesRegex(ValueError,"checksum"):
            transfer.restore(self.target,body)
        path.write_bytes(original)
        with patch.object(transfer,"_check_video",side_effect=ValueError("decode")):
            with self.assertRaisesRegex(ValueError,"decode"):
                transfer.restore(self.target,body)
        self.assertFalse(list(self.target.outputs.iterdir()))
        self.assertFalse(self.target.snapshot()["projects"])
        imported=self.target.project(transfer.restore(self.target,body)["id"])
        scene=imported["scenes"][0]
        self.assertFalse(scene["stale"])
        self.assertEqual(scene["job"]["origin"]["model"],caps.A14B)
        with self.target.open_media(scene["job_id"],"video")[0] as content:
            self.assertEqual(content.read(),sample.read_bytes())
        self.assertEqual(self.target._samples(),{})
        self.assertEqual(self.target.estimate_extension({"source_id":scene["job_id"]})["frames"],49)
        self.assertIsNone(self.target._take())

    @unittest.skipUnless(av,"Pillow is required")
    def test_references_audio_and_export_settings(self):
        self.source=self.open("reference",creator_wan_i2v.MODEL)
        image=io.BytesIO()
        Image.new("RGB",(32,32),"blue").save(image,format="PNG")
        ref=self.source.import_reference(data=image.getvalue())
        sample=io.BytesIO()
        with wave.open(sample, "wb") as track:
            track.setparams((1,2,16000,0,"NONE","not compressed"))
            track.writeframes(bytes(32000))
        audio = self.source.base/"input"/"owned.wav"
        audio.write_bytes(b"broken audio")
        p=self.source.save_project({"request_id":uid(),"title":"Custom","canvas":{"aspect":"16:9"},
              "scenes":[{"id":uid(),"visual_prompt":"Bay","reference_strategy":"upload","reference":ref["id"]}],
              "export_options":{"resolution":1080,"audio":[{"file":"owned.wav","kind":"narration"}]}})
        _,body=self.deliver(p)
        with self.assertRaises((ValueError, OSError)):
            transfer.restore(self.target,body)
        self.assertFalse(list((self.target.base/"input").glob("audio-*.wav")))
        self.assertFalse(self.target.reference_library()["references"])
        audio.write_bytes(sample.getvalue())
        _,body=self.deliver(p)
        imported=self.target.project(transfer.restore(self.target,body)["id"])
        self.assertEqual(imported["export_options"]["resolution"],1080)
        new_file=imported["export_options"]["audio"][0]["file"]
        self.assertEqual((self.target.base/"input"/new_file).read_bytes(),sample.getvalue())
        self.assertNotEqual(imported["scenes"][0]["reference"],ref["id"])
        self.assertEqual(len(self.target.reference_library()["references"]),1)

    @unittest.skipUnless(av,"PyAV is required")
    def test_delivery_survives_two_transfers_without_billing_or_reassembly(self):
        p = self.project()
        clip = Path(__file__).resolve().parents[1]/"docs/evidence/phase21-2/wan-a14b-managed.mp4"
        shutil.copyfile(clip, self.source.outputs/"result.mp4")
        subtitle = "1\n00:00:00,000 --> 00:00:01,000\nDawn\n"
        (self.source.outputs/"result.srt").write_text(subtitle)
        with self.source.transaction():
            job = self.source._enqueue("assembly",dict(title=p["title"],clips=[],project_id=p["id"]))
            job["output"] = dict(filename="result.mp4",width=832,height=480,fps=16,frames=49,srt_url="present")
            self.source._finish(job,"completed")
            p["assembly_id"] = job["id"]
            self.source._save(p)
        for turn in range(2):
            _,body = self.deliver(p)
            p = self.target.project(transfer.restore(self.target,body)["id"])
            self.assertTrue(p["assembly_stale"])
            self.assertTrue(p["assembly"]["imported"])
            with self.assertRaisesRegex(ValueError, "source clip"):
                self.target.estimate_extension({"source_id": p["assembly_id"]})
            self.assertEqual(p["assembly"]["origin"]["model"],caps.A14B)
            for ext,expected in (("video",clip.read_bytes()), ("srt",subtitle.encode())):
                with self.target.open_media(p["assembly_id"],ext)[0] as content:
                    self.assertEqual(content.read(),expected)
            self.assertIsNone(self.target._take())
            if not turn:
                self.source,self.target=self.target,self.open("last",creator_wan_i2v.MODEL)

    def test_gateway_injects_only_the_authenticated_owner_receipt(self):
        from gateway.server import Handler, ServiceClientError
        from types import SimpleNamespace
        from urllib.parse import urlsplit
        session=dict(id="workspace", user_id="one",workspace_path_id="w",application_kind="comfyui")
        keyfile=self.root/"scope"
        keyfile.write_bytes(self.key)
        keyfile.chmod(0o600)
        gate = {"enabled": True, "allow_account_ids": ["one"]}
        h=SimpleNamespace(config={"creator_transfer_key_file":str(keyfile),"creator_portability":gate},command="POST",
            headers={"X-Project-Receipt":"untrusted"},
            runtime=SimpleNamespace(authorize=lambda session, force: {"active":force}))
        digest=hashlib.sha256(b"owned manifest").hexdigest()
        body=json.dumps({"digest":digest,"user_id":"two"}).encode()
        def request():
            return Handler._application_request_bytes(h,session,urlsplit("/workspace/w/proxy/api/creator/portable/import"),
                                                      upgrade=False,body=body)
        raw=request()
        self.assertIn(project_receipt(self.key,"one",digest).encode(),raw)
        self.assertNotIn(project_receipt(self.key,"two",digest).encode(),raw)
        self.assertNotIn(b"untrusted",raw)
        self.assertNotIn(self.key,raw)
        for invalid in (None, {}, {"enabled": True}, {"allow_account_ids": ["one"]},
                        {**gate, "allow_account_ids": "one"}, {**gate, "allow_account_ids": ["two"]}):
            h.config["creator_portability"] = invalid
            with self.assertRaises(ServiceClientError):
                request()
        h.config["creator_portability"] = gate
        for suffix in ("import?x=1", "extra/import", "%69mport", "import/"):
            with self.assertRaises(ServiceClientError):
                Handler._application_request_bytes(h,session,urlsplit("/workspace/w/proxy/api/creator/portable/"+suffix),
                                                    upgrade=False,body=body)
        keyfile.chmod(0o644)
        with self.assertRaises(ServiceClientError):
            request()
        keyfile.chmod(0o600)
        alias = self.root / "key-alias"
        alias.symlink_to(keyfile)
        h.config["creator_transfer_key_file"] = str(alias)
        with self.assertRaises(ServiceClientError):
            request()
        h.config["creator_transfer_key_file"] = str(keyfile)
        h.runtime.authorize=lambda session,force:{"active":False}
        with self.assertRaises(ServiceClientError):
            request()
        h.config={}
        with self.assertRaises(ServiceClientError):
            request()
