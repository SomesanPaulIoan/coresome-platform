"""Private round-trip study using controlled SDR patches and real browser video decoders."""
import json
from pathlib import Path
import subprocess
import sys
import av
import numpy as np
from coresome import creator_media as media

CHART = [[8,8,8],[30,30,30],[128,128,128],[244,244,244],
         [216,83,60],[239,154,91],[188,125,94],[91,52,36],
         [251,140,12],[23,154,158],[85,191,218],[51,109,66],
         [239,14,9],[18,217,14],[19,12,222],[222,30,177]]


def movie(path,edge,profile):
    pixels=np.repeat(np.repeat(np.array(CHART,dtype=np.uint8).reshape(4,4,3),edge//4,axis=0),
                     edge*16//9//4,axis=1)
    src=av.VideoFrame.from_ndarray(pixels,format="rgb24")
    options={"dst_colorspace":"ITU709"} if profile=="709" else {}
    mat={"legacy":2,"601":6,"709":1}[profile]
    if profile=="601":
        sequence=(src.reformat(format="yuv420p",dst_colorspace="ITU601") for _ in range(12))
        media.encode_mp4([],path,(src.width,src.height),24,lambda:None,edit=dict(crf=15),
                         composition=(12,sequence),rgb_composition=True)
    else:
        alternative(src,path,profile,mat,options)
    with av.open(str(path)) as clip:
        v=clip.streams.video[0].codec_context
        tags={k:getattr(v,k) for k in ("colorspace","color_range","color_primaries","color_trc")}
        if v.colorspace!=mat:
            raise ValueError("Check output tags")
        rgb=next(clip.decode(video=0)).to_ndarray(format="rgb24")
        return tags,rgb[src.height//8::src.height//4,src.width//8::src.width//4].reshape(16,3).tolist()


def alternative(src,path,profile,mat,options):
    with av.open(str(path),"w",format="mp4",options={"movflags":"+faststart"}) as mux:
        stream=mux.add_stream("libx264",rate=24)
        c=stream.codec_context
        c.width,c.height=src.width,src.height
        c.thread_count=2
        c.pix_fmt="yuv420p"
        c.options={"crf":"15","preset":"veryfast"}
        if profile!="legacy":
            c.colorspace=mat
            c.color_range=1
            c.color_trc=1
            c.color_primaries=1
        for i in range(12):
            frame=src.reformat(format="yuv420p",**options)
            frame.pts=i
            for packet in stream.encode(frame):
                mux.mux(packet)
        for packet in stream.encode():
            mux.mux(packet)


def run(root):
    root.mkdir(exist_ok=False)
    rows={}
    for height in (432,1080,2160):
        for profile in ("legacy","601","709"):
            file=f"{height}-{profile}.mp4"
            tags,reference=movie(root/file,height,profile)
            rows[file]=dict(tags=tags,pyav=reference)
    out=root/"measure.json"
    out.write_text(json.dumps(rows)+"\n")
    subprocess.run(["node","web/e2e/phase299-colour.mjs",str(root.resolve())],check=True)
    for name,row in json.loads(out.read_bytes()).items():
        meta=rows[name]
        for engine,patches in (("chrome",row["chrome"]),("pyav",meta.pop("pyav"))):
            diff=np.abs(np.array(patches)-np.array(CHART))
            meta[engine]=dict(mae=round(float(diff.mean()),3),worst=int(diff.max()),readings=patches)
        print(name,*[(meta[k]["mae"],meta[k]["worst"]) for k in ("chrome","pyav")],flush=True)
    (root/"result.json").write_text(json.dumps(dict(expected=CHART,rows=rows),indent=2)+"\n")


if __name__=="__main__":
    run(Path(sys.argv[1]))
