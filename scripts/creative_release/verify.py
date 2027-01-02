"""Rehash the six pinned Image Studio entries on the host without writing the cache."""

import json
import subprocess

from coresome.creator_capabilities import _image_pins
from scripts.creative_release.agent import ROOT, VERSION, git
from scripts.phase28_1.release import FEATURES

CHECK = """
import sys,json
from pathlib import Path
active=Path('/opt/coresome/current').resolve(strict=True)
assert active==Path('/opt/coresome/releases')/sys.argv[1]
sys.path.insert(0,str(active))
from coresome.model_cache import validate_manifest
directory=Path('/var/lib/coresome-model-cache')
for name,data in json.load(sys.stdin).items():
    assert name==data["cache_id"]
    path=directory/name/data["revision"]
    assert path.resolve(strict=True)==path
    result=validate_manifest(data,budget_bytes=288*1024**3,cache_root=path,verify_full=True)
    assert result["verified_files"]==len(data["files"])
"""


def manifests():
    pins = _image_pins(FEATURES + ["qwen-edit"])
    docs = {}
    for name, revision in pins.items():
        paths = [
            ROOT / "models" / sub / (name + ".json") for sub in ("cache", "candidates")
        ]
        (path,) = [f for f in paths if f.is_file()]
        docs[name] = json.loads(git("show", "HEAD:" + str(path.relative_to(ROOT))))
        assert docs[name]["revision"] == revision
    assert len(docs) == 6
    return docs


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    data = manifests()
    subprocess.run(
        [
            "sudo",
            "-n",
            "ionice",
            "-c",
            "3",
            "nice",
            "-n",
            "15",
            "python3",
            "-IB",
            "-c",
            CHECK,
            VERSION,
        ],
        input=json.dumps(data).encode(),
        timeout=1200,
        check=True,
    )
    print(
        json.dumps(
            {
                "source": git("rev-parse", "HEAD").decode().strip(),
                "agent": VERSION,
                "verified": {k: v["revision"] for k, v in data.items()},
                "bytes": sum(v["total_bytes"] for v in data.values()),
            },
            indent=2,
        )
    )
