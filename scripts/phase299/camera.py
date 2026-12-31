"""Measure the direction advisory on verified physical originals and controlled digital moves."""
import json
from pathlib import Path
import sys
import time
import av
import numpy as np

from coresome import creator_media as media, creator_timeline as timeline
from scripts.phase298.production import digest
from scripts.phase299.master import SIZE,verified

MOVES={"left":"Pan left","right":"Pan right","up":"Tilt up","down":"Tilt down","in":"Dolly in","out":"Dolly out"}
INTENTS={label:(label,axis,sign) for label,axis,sign in media.CameraReview.presets.values()}


def evaluate(path,start,stop,label):
    camera=media.CameraReview(INTENTS[label],24)
    shot=media.ShotReview(camera)
    seconds=0
    with av.open(str(path)) as clip:
        v=clip.streams.video[0]
        v.codec_context.thread_count=2
        for i,pic in enumerate(clip.decode(video=0)):
            if i>=stop:
                break
            if (pic.width,pic.height) not in ((1920,1088),SIZE) or pic.pts*pic.time_base*24!=i:
                raise ValueError("Check input")
            if i>=start:
                now=time.monotonic()
                shot.observe(pic)
                seconds+=time.monotonic()-now
    if shot.frames!=stop-start:
        raise ValueError("Check decode")
    return dict(sha256=digest(path),intent=label,interval=[start,stop],samples=len(camera.samples),
                windows=camera.windows,warning=camera.result(),review=shot.warnings(24),
                measured_percent=(np.sum(camera.samples,axis=0)*100).round(3).tolist() if camera.samples else None,
                review_seconds=round(seconds,4))


def controls(root):
    # Move the same source through the actual editor crop path in all six
    # directions. A digital zoom demonstrates expansion, never parallax.
    folder=root/"Camera"
    folder.mkdir(mode=0o700,exist_ok=False)
    source,shot,_=verified(root,"rig2-long/blue")
    for direction,label in {"fixed":"Tripod",**MOVES}.items():
        name=folder/(direction+".mp4")
        clip={} if direction=="fixed" else dict(reframe=timeline.reframe(dict(move=direction,amount=10,ease="smooth")))
        def frames():
            with av.open(str(source)) as movie:
                movie.streams.video[0].codec_context.thread_count=2
                for n,pic in enumerate(movie.decode(video=0)):
                    if n>=120:
                        break
                    layer=pic.to_image().crop((0,4,1920,1084))
                    if clip:
                        layer=timeline.move_layer(layer,SIZE,clip,n/119)
                    yield av.VideoFrame.from_image(layer).reformat(format="yuv420p")
        result=media.encode_mp4([],name,SIZE,24,lambda:None,
            edit=dict(crf=15,max_mbps=35,provenance="Coresome | measured digital framing experiment"),
            composition=(120,frames()))
        control=evaluate(name,0,120,label)
        _,axis,sign=INTENTS[label]
        vals=control["measured_percent"]
        ok=control["samples"]>=.7*control["windows"] and vals and (
            max(map(abs,vals))<3.5 if axis is None else sign*vals[axis]>6)
        result.update(assessment=control,framing=clip,passed=bool(ok),source=shot["sha256"])
        name.with_suffix(".json").write_text(json.dumps(result,indent=2)+"\n")
        print(label,vals,control["samples"],control["warning"],bool(ok),flush=True)


def originals(root):
    # Treat forward motion as an expansion probe only. No subject,
    # orbit, lateral-parallax or semantic inference is performed here.
    report={}
    for rig in ("rig2","rig4"):
        for stem,label in (("first/terrace","Dolly in"),("first/linen","Tripod"),
                           ("extend/pool","Tilt down"),("long/blue","Tripod"),
                           ("long/headland","Dolly in"),("first/glass","Pan right")):
            key=rig+"-"+stem
            src,_,(a,b)=verified(root,key)
            row=report[key]=evaluate(src,a,b,label)
            print(key,row["measured_percent"],row["samples"],row["warning"],flush=True)
    return report


if __name__=="__main__":
    root=Path(sys.argv[1])
    if sys.argv[2]=="controls":
        controls(root)
    else:
        report=originals(root)
        Path(sys.argv[2]).write_text(json.dumps(report,indent=2)+"\n")
