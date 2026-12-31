"""Signal the witnessed RGB-to-YUV conversion on our private HD and UHD films. Never apply to user media."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile

import av
from scripts.phase299.film_uhd import packets, digest, MODEL

FILMS = ("casa-r2", "automatic", "automatic-r2", "mare", "verre", "casa")


def planes(path, count, size, tags):
    data = hashlib.sha256()
    with av.open(str(path)) as clip:
        v, = clip.streams.video
        ctx = v.codec_context
        if ((ctx.colorspace,ctx.color_range,ctx.color_primaries,ctx.color_trc)!=tags or
                (v.width,v.height)!=size or v.frames!=count or v.average_rate!=24):
            raise ValueError(f"Check signal and format of {path.name}")
        ctx.thread_count = 2
        for i,pic in enumerate(clip.decode(video=0)):
            if pic.pts*pic.time_base*24!=i or pic.format.name!="yuv420p":
                raise ValueError("Check film cadence")
            data.update(pic.to_ndarray().tobytes())
        if i+1!=count:
            raise ValueError("Incorrect frame count")
    return data.hexdigest()


def signal(root,name,ffmpeg,uhd=False):
    if name not in FILMS:
        raise ValueError("Select an authored film")
    base=root/(name+".mp4")
    story=json.loads(base.with_suffix(".json").read_bytes())
    if not story.get("review_only") or not story["sync"] or digest(base)!=story["sha256"]:
        raise ValueError("Check authored master")
    src=root/"finish"/(name+"-4k.mp4") if uhd else base
    meta=json.loads(src.with_suffix(".json").read_bytes())
    if uhd and (meta["model"]!=MODEL or meta["source"]!=story["sha256"] or meta["native"]):
        raise ValueError("Check enhancement lineage")
    if src.is_symlink() or digest(src)!=meta["sha256"] or story["frames"]!=meta["frames"]:
        raise ValueError("Check source identity")
    dest=root/"Films"/src.name
    dest.parent.mkdir(parents=True,exist_ok=True)
    if dest.exists() or dest.with_suffix(".json").exists():
        raise ValueError("Choose a fresh signed viewing copy")
    count=meta["frames"]
    size=(3840,2160) if uhd else (1920,1080)
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        temp=Path(tmp)/"signal.mp4"
        subprocess.run([str(ffmpeg),"-nostdin","-v","error","-n","-i",str(src),
            "-map","0:v:0","-map","0:a:0","-c","copy","-bsf:v",
            "h264_metadata=colour_primaries=1:transfer_characteristics=1:matrix_coefficients=6:video_full_range_flag=0",
            "-colorspace","smpte170m","-color_primaries","bt709","-color_trc","bt709","-color_range","tv",
            "-movflags","+faststart+write_colr","-movie_timescale","48000",str(temp)],check=True)
        aac=packets(src,count//24)
        if packets(temp,count//24)!=aac:
            raise ValueError("Changed audio")
        pixels=planes(src,count,size,(2,0,2,2))
        if planes(temp,count,size,(6,1,1,1))!=pixels:
            raise ValueError("Changed YUV")
        result=dict(meta,sha256=digest(temp),bytes=temp.stat().st_size,pre_tag_sha256=meta["sha256"],
                    colour=dict(matrix="SMPTE 170M",range="limited",trc="BT.709",primaries="BT.709",
                                decoded_planes_sha256=pixels,aac=aac))
        if "sync" in meta:
            result["sync"]=dict(meta["sync"],sha256=result["sha256"])
        data=Path(tmp)/"report.json"
        data.write_text(json.dumps(result,indent=2)+"\n")
        os.link(temp,dest)
        os.link(data,dest.with_suffix(".json"))
    print(dest.name,count,"same pixels and audio",flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("root",type=Path)
    p.add_argument("ffmpeg",type=Path)
    p.add_argument("names",nargs="+",choices=FILMS)
    p.add_argument("--uhd",action="store_true")
    a=p.parse_args()
    for name in a.names:
        signal(a.root,name,a.ffmpeg,a.uhd)
