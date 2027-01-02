"""Signal an exact four-line top and bottom display crop in the original H.264 bitstream."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

import av
import numpy as np

from scripts.phase2912.quality import digest
from scripts.phase30.verify import verify_stage,verify_video


def crop(source,target,ffmpeg,n,fps,*,exact_wan_clock=False):
    clock=[]
    if exact_wan_clock:
        if (n,fps)!=(17,15):
            raise ValueError("Expected the short Wan control")
        clock=["-movie_timescale","15360","-video_track_timescale","15360"]
    subprocess.run([str(ffmpeg),"-nostdin","-loglevel","error","-n","-i",str(source),"-map","0:v:0",
                    "-c:v","copy","-bsf:v","h264_metadata=crop_top=4:crop_bottom=4",
                    *clock,"-movflags","+faststart",str(target)],check=True,timeout=120)
    report=verify_video(target,n,fps,[1920,1080])
    hashes=[]
    with av.open(str(source)) as src,av.open(str(target)) as dst:
        for clip in (src,dst):
            clip.streams.video[0].codec_context.thread_count=2
        for i,(before,after) in enumerate(zip(src.decode(video=0),dst.decode(video=0),strict=True)):
            if (before.format.name!="yuv420p" or after.format.name!="yuv420p"
                    or before.pts*before.time_base*fps!=i or (before.width,before.height)!=(1920,1088)):
                raise ValueError("Wrong source format or clock")
            yuv=before.to_ndarray()
            # Each chroma plane packs two 960-wide rows into each row of the flat ndarray.
            expect=np.concatenate([yuv[4:1084],yuv[1089:1359],yuv[1361:-1]])
            if not np.array_equal(after.to_ndarray(),expect):
                raise ValueError(f"Display crop changed samples at {i}")
            hashes.append(hashlib.sha256(expect).hexdigest())
    if len(hashes)!=n:
        raise ValueError("Changed frame count")
    report.update(source_sha256=digest(source),yuv420p_sha256=hashes,encoded_by="H.264 display window, stream copy",
                  crop_top=4,crop_bottom=4,ffmpeg_sha256=digest(Path(ffmpeg).resolve()))
    return report


def present(folder,ffmpeg):
    check=verify_stage(folder)
    name=folder.name.rsplit("-",1)[1]
    source=folder/(name+".mp4")
    dest=folder/"native-1080.mp4"
    report=crop(source,dest,ffmpeg,check["video"]["frames"],15)
    if report["source_sha256"]!=check["video"]["sha256"]:
        raise ValueError("Changed direct source")
    with dest.with_suffix(".json").open("x") as stream:
        json.dump(report,stream,indent=2,allow_nan=False)
    print(folder.name,len(report["yuv420p_sha256"]),"pixel-exact",report["sha256"])


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("ffmpeg",type=Path)
    p.add_argument("folder",type=Path)
    args=p.parse_args()
    present(args.folder,args.ffmpeg)
