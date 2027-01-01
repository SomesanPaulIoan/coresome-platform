"""Conform the first 225 native pictures, requiring lossless presentation order and unchanged pixels."""
import argparse
from fractions import Fraction
import hashlib
from pathlib import Path
import json
import subprocess

import av

from scripts.phase2912.quality import digest
from scripts.phase29audit.cases import read
from scripts.phase30.verify import verify_video


def copy_prefix(source,dest,ffmpeg,n,*,lossless_fallback=False):
    if n<=0 or dest.exists() or dest.with_suffix(".json").exists():
        raise ValueError("Invalid trim or destination already occupied")
    with av.open(str(source)) as clip:
        v,=clip.streams.video
        grid=[v.width,v.height]
        if v.average_rate!=15 or v.frames<=n:
            raise ValueError("Missing support pictures")
        times=[p.pts*p.time_base for p in clip.demux(v) if p.pts is not None]
        reordered=sorted(times[:n])!=[Fraction(i,15) for i in range(n)]
        if reordered and not lossless_fallback:
            raise ValueError("H.264 picture order crosses requested endpoint")
    codec=["-c:v","libx264","-qp","0","-threads","2","-preset","fast","-pix_fmt","yuv420p"] if reordered else ["-c:v","copy"]
    subprocess.run([str(ffmpeg),"-nostdin","-loglevel","error","-n","-threads","2","-i",str(source),"-map","0:v:0",
                    *codec,"-frames:v",str(n),"-movflags","+faststart",str(dest)],
                   check=True,timeout=300)
    report=verify_video(dest,n,15,grid)
    hashes=[]
    with av.open(str(dest)) as trimmed,av.open(str(source)) as full:
        for clip in (trimmed,full):
            clip.streams.video[0].codec_context.thread_count=2
        previous=full.decode(video=0)
        for picture in trimmed.decode(video=0):
            before=next(previous)
            if (before.pts*before.time_base!=picture.pts*picture.time_base or
                    before.to_ndarray().tobytes()!=picture.to_ndarray().tobytes()):
                raise ValueError("Native samples changed")
            hashes.append(hashlib.sha256(picture.to_ndarray()).hexdigest())
    if report["repeats"] or len(hashes)!=n:
        raise ValueError("Missing motion")
    report.update(source_sha256=digest(source),yuv420p_sha256=hashes,
                  encoded_by="H.264 lossless QP 0" if reordered else "H.264 packet copy",
                  ffmpeg_sha256=digest(Path(ffmpeg).resolve()))
    return report


def source_for(folder):
    source=folder/"native-1080.mp4"
    raw=read(source.with_suffix(".json"))
    if (folder.name not in ("rig2-walk","rig4-walk") or raw["frames"]!=228 or raw["grid"]!=[1920,1080]
            or raw["sha256"]!=digest(source) or raw["source_sha256"]!=digest(folder/"walk.mp4")):
        raise ValueError("Require the verified walk checkpoint")
    return source,raw


def viewing_copy(folder,ffmpeg):
    """Browser-friendly 4:2:0 copy. Keep the separately verified lossless cut."""
    import cv2

    source,raw=source_for(folder)
    dest=folder/"view-15.mp4"
    if dest.exists() or dest.with_suffix(".json").exists():
        raise FileExistsError(dest)
    subprocess.run([str(ffmpeg),"-loglevel","error","-nostdin","-n","-threads","2","-i",str(source),
                    "-map","0:v:0","-frames:v","225","-c:v","libx264","-pix_fmt","yuv420p","-crf","7",
                    "-preset","fast","-threads","3","-movflags","+faststart",str(dest)],check=True,timeout=300)
    report=verify_video(dest,225,15,[1920,1080])
    errors=[]
    with av.open(str(source)) as orig,av.open(str(dest)) as trimmed:
        for clip in (orig,trimmed):
            clip.streams.video[0].codec_context.thread_count=2
        for before,after in zip(orig.decode(video=0),trimmed.decode(video=0)):
            if before.pts*before.time_base!=after.pts*after.time_base:
                raise ValueError("Changed source clock")
            errors.append(float(cv2.absdiff(before.to_ndarray(),after.to_ndarray())[:1080].mean()))
    if report["repeats"] or len(errors)!=225 or max(errors)>=1:
        raise ValueError("Check playback copy")
    report.update(source_sha256=raw["sha256"],mean_y=sum(errors)/len(errors),peak_y=max(errors),crf=7)
    with dest.with_suffix(".json").open("x") as stream:
        json.dump(report,stream,indent=2,allow_nan=False)
        stream.write("\n")
    print(dest,report["frames"],report["seconds"],report["mean_y"],report["peak_y"])


def export(folder,ffmpeg):
    source,raw=source_for(folder)
    dest=folder/"native-15.mp4"
    report=copy_prefix(source,dest,ffmpeg,225,lossless_fallback=True)
    if report["yuv420p_sha256"]!=raw["yuv420p_sha256"][:225]:
        raise ValueError("Presentation differs from verified crop")
    with dest.with_suffix(".json").open("x") as stream:
        json.dump(report,stream,indent=2,allow_nan=False)
        stream.write("\n")
    print(dest,report["frames"],report["seconds"],report["sha256"])


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder",type=Path)
    p.add_argument("ffmpeg",type=Path)
    p.add_argument("--view",action="store_true")
    args=p.parse_args()
    (viewing_copy if args.view else export)(args.folder,args.ffmpeg)
