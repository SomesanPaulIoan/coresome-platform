"""Preserve the two approved opening clocks and the exact code that produced them, without weights."""
import argparse
import hashlib
import json
from pathlib import Path
import platform
import subprocess
import zipfile

import av
import cv2
import numpy
import PIL
import torch

from coresome.creator_inference import RIFE
from scripts.phase2912.quality import digest
from scripts.phase29audit.cases import read
from scripts.phase30.keep import SELECTED
from scripts.phase30.native import HERE
from scripts.phase30.sync import playback

REPO=HERE.parents[1]
EVIDENCE=REPO/"docs/evidence/phase30"
REVISION="bbe75f81c48813438fff025432ce9fe4fe5c26f6"
APPROVED="c2226188d5ccf03ab1606b378e933f690adaed55a653fb7db060e2b0910cb09e"
BENCHMARK="0c9a7c8db24121c4e1e98cdf191a47fb9a3409f594127b48cb9bea60e4bba87b"
SOURCES=("coresome/creator_inference.py","coresome/creator_media.py",
         "scripts/phase30/timing.py","scripts/phase30/playout.py","scripts/phase30/aperture.py",
         "scripts/phase30/sync.py","scripts/phase30/native.py","scripts/phase30/history.py",
         "scripts/phase30/dense.py","docs/licenses/Practical-RIFE-MIT.txt")


def validate(engine,n):
    if (engine["intermediate_frames"]!=2*n or
            any(engine[k] for k in ("cut_holds","duplicate_holds","endpoint_holds","restored_frames","upscaled_frames"))):
        raise ValueError("Unexpected hold, processing or missing temporal direction")


def freeze(root,weights):
    folder=root/"rig2-opening"
    display,n=playback(folder)
    native=folder/"native-1080.mp4"
    report=read(display.with_suffix(".json"))
    compare=folder/"benchmark.mp4"
    evidence=read(EVIDENCE/"openings.json")
    if (digest(native)!=SELECTED or digest(display)!=APPROVED or digest(compare)!=BENCHMARK or n!=150
            or read(compare.with_suffix(".json"))["inputs"]!=[SELECTED,APPROVED]
            or evidence["preferred"]!=SELECTED or RIFE!=tuple(report["model"])
            or digest(weights/RIFE[2])!=RIFE[4] or report["precision"]!="float32"):
        raise ValueError("Approved reference, playback or interpolator changed")
    validate(report["engine"],75)
    test=read(root/"Opening-Replay/test.json")
    if (not test["same_bytes"] or test["source"]!=SELECTED or test["repeats"]
            or test["expected"]!=APPROVED or test["sha256"]!=APPROVED
            or digest(root/"Opening-Replay/replay.mp4")!=APPROVED):
        raise ValueError("Independent playback did not match")
    validate(test["engine"],75)
    settings=dict(source=SELECTED,playback=APPROVED,benchmark=BENCHMARK,opening_checkpoint=evidence["sha256"],
                  generation_fps=15,display_fps=30,grid=[1920,1088],visible=[1920,1080],revision=REVISION,
                  model=RIFE,precision="float32",device="cpu",torch_threads=2,opencv_threads=1,
                  tile_setting=320,fraction=.5,forward_weight=.5,reverse_weight=.5,
                  mixing="cv2.addWeighted on rounded RGB24 predictions",originals="unmodified YUV420P encoder inputs",
                  export=dict(codec="libx264",preset="slow",threads=2,crf=9,pix_fmt="yuv420p"),
                  environment=dict(python=platform.python_version(),torch=torch.__version__,av=av.__version__,
                      libraries=av.library_versions,numpy=numpy.__version__,opencv=cv2.__version__,pillow=PIL.__version__),
                  replay=test)
    files={}
    target=root/"Masterpiece-Reference.zip"
    source=root/"Openings.zip"
    if digest(source)!=evidence["sha256"]:
        raise ValueError("Opening archive changed")
    with zipfile.ZipFile(source) as opening,zipfile.ZipFile(target,"x") as archive:
        def add(key,raw):
            if key in files or key.startswith("/") or ".." in Path(key).parts:
                raise ValueError("Unexpected path")
            files[key]=hashlib.sha256(raw).hexdigest()
            archive.writestr(key,raw)
        for key,h in evidence["entries"].items():
            if key.startswith(("inputs/","rig2-opening/")) or key=="NOTICES":
                add(key,opening.read(key))
                if files[key]!=h:
                    raise ValueError("Damaged input")
        for path in (display,compare,display.with_suffix(".json"),compare.with_suffix(".json")):
            add("rig2-opening/"+path.name,path.read_bytes())
        for key in SOURCES:
            raw=subprocess.check_output(["git","show",REVISION+":"+key],cwd=REPO)
            if raw!=(REPO/key).read_bytes():
                raise ValueError("Changed source program")
            add("source/"+key,raw)
        add("playback.json",json.dumps(settings,indent=2).encode())
        add("README.txt",b"""Shore | Masterpiece reference, private archive

Open rig2-opening/benchmark.mp4 for the approved comparison. Inspect native-1080.mp4
and playback-symmetric-30.mp4 separately for full detail. The 76th native picture
provides the right neighbor of the final midpoint of this five-second preview.

The first shot in settings.json produced this performance. Later prompts describe
planned movement only. The original FP32 opening trajectory is latent0.npz.
Keep its motion state with its own source rig. The exact inference programs are
in inputs. The playback settings and repeatability test are in playback.json.
The source snapshot records relevant files from the private repository. Weights
are identified by digest and must be obtained separately. This is a preservation
copy, not a standalone installer. Run shasum -a 256 -c SHA256SUMS after extraction.
""")
        archive.writestr("SHA256SUMS","".join(f"{h}  {k}\n" for k,h in sorted(files.items())))
    with zipfile.ZipFile(target) as archive:
        if archive.testzip() is not None or len(archive.namelist())!=len(files)+1:
            raise ValueError("Invalid archive")
        for key,h in files.items():
            if hashlib.sha256(archive.read(key)).hexdigest()!=h:
                raise ValueError("Damaged checkpoint")
    target.chmod(0o400)
    return dict(settings=settings,files=files,sha256=digest(target),bytes=target.stat().st_size)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("root",type=Path)
    p.add_argument("weights",type=Path)
    p.add_argument("manifest",type=Path)
    args=p.parse_args()
    saved=freeze(args.root,args.weights)
    with args.manifest.open("x") as out:
        json.dump(saved,out,indent=2)
        out.write("\n")
    print(saved["sha256"],saved["bytes"])
