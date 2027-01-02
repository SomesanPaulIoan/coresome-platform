import hashlib
import io
from importlib.util import find_spec
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch


@unittest.skipUnless(find_spec("torch") and find_spec("safetensors"), "Tensor tools")
class BufferedDiT(unittest.TestCase):
    def test_exact_f32_views_and_reuse(self):
        import torch
        from safetensors.torch import save, load
        from scripts.dual.shard import Buffer
        source = {"blocks.2.z": torch.arange(64).float(), "blocks.1.a": torch.eye(8)}
        first = save(source, metadata={"format": "pt"})
        second = save({"projection": torch.ones(3)})
        buf = Buffer(len(first))
        for data in (first, second):
            buf.pos = 0
            for chunk in (data[:81], data[81:]):
                buf.write(chunk)
            sha = hashlib.sha256(data).hexdigest()
            actual = dict(buf.tensors(len(data), sha))
            expected = load(data)
            self.assertEqual(list(actual), sorted(expected))
            for name in actual:
                self.assertTrue(torch.equal(actual[name], expected[name]))
            with self.assertRaises(ValueError):
                list(buf.tensors(len(data), "0"*64))
            with self.assertRaises(ValueError):
                list(buf.tensors(len(data)-1, sha))
            with self.assertRaises(ValueError):
                buf.write(first)

    def test_require_complete_f32_layout(self):
        from scripts.dual.shard import validate, Buffer, MAX_BYTES
        with self.assertRaises(ValueError):
            Buffer(MAX_BYTES+1)
        desc = dict(dtype="F32", data_offsets=[0, 4], shape=[1])
        for tensor in (dict(desc, dtype="F16"), dict(desc, data_offsets=[4, 8]), dict(desc, shape=[2])):
            with self.assertRaises(ValueError):
                validate({"key": tensor}, 4)
        with self.assertRaises(ValueError):
            validate({"key": desc, "other": desc}, 8)

    @unittest.skipUnless(Path("/mnt/data/phase30/Baseline/trial.json").is_file(), "Private frozen worker")
    def test_private_transfer_path(self):
        from scripts.dual.launch import Dual
        from scripts.dual.shard import Buffer
        before = Dual(SimpleNamespace(mode="guided"))
        after = Dual(SimpleNamespace(mode="guided-buffer", rig="rig2"))
        self.assertEqual(before.params, after.params)
        self.assertEqual(before.digest, after.digest)
        self.assertEqual({k for k in after.files if after.files[k] != before.files.get(k)},
                         {"setup_case.py", "weights.py", "shard.py"})
        after.script(["test", "test"])
        with self.assertRaises(ValueError):
            Dual(SimpleNamespace(mode="guided-buffer", rig="rig3"))
        ns = {}
        with patch.dict("sys.modules", {"upstream": SimpleNamespace(PublicRedirect=object)}):
            exec(after.files["weights.py"], ns)
        data = b"bounded transfer"
        def fake(request, **kwargs):
            response = io.BytesIO(data)
            response.status = 200
            return response
        model = ["test/model", "a"*40, {"slot": ("x", len(data), hashlib.sha256(data).hexdigest())}]
        target = Buffer(len(data))
        with patch.object(Path, "cwd", return_value=Path("/workspace")), \
                patch("urllib.request.build_opener", return_value=SimpleNamespace(open=fake)), \
                patch("os.statvfs", return_value=SimpleNamespace(f_bavail=10**10, f_frsize=1)), \
                patch("builtins.open", side_effect=AssertionError("Unexpected disk write")):
            ns["receive"](model, lambda: None, target)
        self.assertEqual(target.data, data)
        self.assertEqual(target.tell(), len(data))
