"""Measure the approved A14B FP8 placements with the same scene on Ada and Blackwell."""
from pathlib import Path
import json
import subprocess
import sys
import av
from PIL import Image,ImageOps


def prepare(params,batches,report,artifact,check):
    with Image.open("Perfume-native.png") as original:
        ImageOps.fit(original.convert("RGB"),(480,832),centering=(.5,.7)).save("reference.png")
    report["request"]=params
    proc=subprocess.run([sys.executable,"-B","creator_wan_i2v.py","."],input=json.dumps(params),text=True,
        stdout=subprocess.DEVNULL,stderr=subprocess.PIPE,timeout=575)
    if proc.returncode:
        report["errors"]=[s.split(":")[0] for s in proc.stderr.splitlines() if
            "Error:" in s and s.split(":")[0].isidentifier()][-2:]
        raise RuntimeError("Model did not finish")
    report["distributed"]=json.loads(Path("runtime.json").read_bytes())
    with av.open("native.mkv") as clip, av.open("amber14.mp4","w") as out:
        track=out.add_stream("libx264",rate=16)
        track.width,track.height,track.pix_fmt=480,832,"yuv420p"
        track.options={"crf":"14","threads":"2"}
        for n,frame in enumerate(clip.decode(video=0)):
            check()
            assert frame.width==480 and frame.height==832
            frame.pts=None
            out.mux(track.encode(frame))
        out.mux(track.encode())
        assert n==48
    artifact("amber14.mp4")
    return dict(model="Wan 2.2 I2V A14B",fps=16,frames=49)
