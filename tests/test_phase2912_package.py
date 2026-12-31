"""Media packages retain the project boundary and never accept client file names."""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
import uuid
import zipfile
from unittest.mock import patch

from coresome import creator_portability as transfer
from coresome.creator_queue import CreatorQueue


class MediaPackageTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.q = CreatorQueue(Path(tmp.name)/"ComfyUI",None,None,start=False)
        self.addCleanup(self.q.close)
        self.audio = self.q.base/"input"/"owned.wav"
        self.audio.write_bytes(b"recorded input")
        (self.audio.parent/"unrelated.wav").write_bytes(b"other project")
        p = self.q.save_project(dict(request_id=str(uuid.uuid4()), title="Hidden project",
            scenes=[dict(id=str(uuid.uuid4()),visual_prompt="Private prompt")],
            export_options=dict(audio=[dict(file="owned.wav",kind="narration")])))
        self.body = dict(id=p["id"],version=p["version"],files=["../unrelated.wav"])
        plan = transfer.export_media(self.q,self.body,prepare=True)
        self.assertEqual(plan["files"],1)
        self.body.update(digest=plan["digest"],seal="a"*64)
        self.directory = self.q.base/"output"

    def test_digest_namespace_and_contents(self):
        normal = transfer.export(self.q,self.body,prepare=True)
        self.assertNotEqual(normal["digest"],self.body["digest"])
        result = transfer.export_media(self.q,self.body)
        self.assertEqual(result,transfer.export_media(self.q,self.body))
        path = self.directory/result["filename"]
        self.assertEqual(result["bytes"],path.stat().st_size)
        self.assertEqual(path.name,"media-"+hashlib.sha256(path.read_bytes()).hexdigest()+".zip")
        with zipfile.ZipFile(path) as archive:
            self.assertEqual(archive.namelist(),["001-audio.wav","index.json"])
            self.assertEqual(archive.read("001-audio.wav"),self.audio.read_bytes())
            self.assertNotIn(b"Private prompt",archive.read("index.json"))
            self.assertEqual(len(json.loads(archive.read("index.json"))),1)
        path.write_bytes(b"unknown")
        with self.assertRaises(ValueError):
            transfer.export_media(self.q,self.body)
        self.assertEqual(path.read_bytes(),b"unknown")

    def test_receipt_identity_and_interruption(self):
        for args in (dict(version=-1),dict(seal=None),dict(digest="0"*64)):
            with self.assertRaises(ValueError):
                transfer.export_media(self.q,dict(self.body,**args))
        with patch.object(transfer.os,"link",side_effect=InterruptedError):
            with self.assertRaises(InterruptedError):
                transfer.export_media(self.q,self.body)
        self.audio.write_bytes(b"new")
        with self.assertRaises(ValueError):
            transfer.export_media(self.q,self.body)
        self.assertFalse(list(self.directory.glob("*.zip")))
