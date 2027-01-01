from importlib.util import find_spec
from pathlib import Path
import tempfile
import unittest


@unittest.skipUnless(find_spec("numpy"),"Requires numpy")
class Recovery(unittest.TestCase):
    def test_immutable_archive_and_invalid_payloads(self):
        from scripts.phase30.safepoint import write_new,read_latent
        with tempfile.TemporaryDirectory() as work:
            path=Path(work)/"test"
            write_new(path,b"saved")
            with self.assertRaises(FileExistsError):
                write_new(path,b"changed")
            self.assertEqual(path.read_bytes(),b"saved")
        with self.assertRaises(ValueError):
            read_latent(b"",20)

    @unittest.skipUnless(Path("/mnt/data/phase30/rig2-walk/latent1.npz").is_file(),"Private control")
    def test_prior_complete_window(self):
        from scripts.phase30.safepoint import validate
        import json
        root=Path("/mnt/data/phase30")
        a=root/"rig2-opening"
        b=root/"rig2-walk"
        first=json.loads((a/"trial.json").read_bytes())
        second=json.loads((b/"trial.json").read_bytes())
        original=(a/"latent0.npz").read_bytes()
        new=(b/"latent1.npz").read_bytes()
        sha=second["artifacts"]["latent1.npz"]
        proof=validate(original,first,new,sha)
        self.assertEqual(proof["native_motion_pictures"],152)
        self.assertEqual(proof["next_sha256"],second["segments"][1]["next_sha256"])
        self.assertEqual(proof["latent_sha256"],second["segments"][1]["latent_sha256"])
        with self.assertRaises(ValueError):
            validate(original,first,new[:-1],sha)
        first["segments"][0]["next_sha256"]="0"*64
        with self.assertRaises(ValueError):
            validate(original,first,new,sha)

    @unittest.skipUnless(Path("/mnt/data/phase30/rig4-walk/saved-window.json").is_file()
                         and find_spec("torch"),"Requires the private recovered take")
    def test_interrupted_take_restores_the_original_context(self):
        import hashlib
        import os
        from types import SimpleNamespace
        import torch
        from scripts.phase30.safepoint import replay_inputs
        settings,inputs,proof=replay_inputs(Path("/mnt/data/phase30"))
        self.assertEqual(len(settings["prior"]),2)
        self.assertEqual(settings["shots"][2]["seed"],31102)
        self.assertEqual(proof["combined_sha256"],"7f1c0abedd9bc657d0e87b1bafefbc02cd489bdbf361f0903bb8dcbf1f1136ac")
        def fingerprint(x):
            return hashlib.sha256(x.contiguous().numpy().tobytes()).hexdigest()
        core=SimpleNamespace(torch=torch,latent_hash=fingerprint,
                             history=lambda a,x,keep:torch.cat((a,x[:,:,-keep:]),dim=2))
        # Run the reviewed local helper with only its prefix length changed.
        source=Path("scripts/phase30/history.py").read_text().replace('not in ((1,"walk"),(3,"scene"))','!=(2,"walk")')
        self.assertEqual(source.encode(),inputs["history.py"])
        ns={}
        exec(compile(source,"history.py","exec"),ns)
        original=Path.cwd()
        with tempfile.TemporaryDirectory() as work:
            for record in settings["prior"]:
                for k in record["chunks"]:
                    (Path(work)/k).write_bytes(inputs[k])
            try:
                os.chdir(work)
                report={"segments":[]}
                anchor,parts,next_context=ns["restore"](core,settings,report,lambda:None)
            finally:
                os.chdir(original)
        self.assertEqual(fingerprint(next_context),proof["next_sha256"])
        self.assertEqual(fingerprint(torch.cat([anchor]+[x[:,:,n:] for x,n in parts],2)),proof["combined_sha256"])
