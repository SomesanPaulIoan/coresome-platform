"""Post-review color check on one fixed, central area of the amber glass study."""
import argparse
import json
from pathlib import Path

import av
import cv2
import numpy as np

from scripts.phase29audit.playback import shot,validate


def color(pic):
    """Same center box within the common 16:9 viewing aperture of every source."""
    h,w,_=pic.shape
    active=round(w*9/16)
    if h<active:
        raise ValueError("Check aspect ratio")
    top=(h-active)//2
    area=pic[top+round(.68*active):top+round(.84*active),round(.45*w):round(.55*w)]
    sat=cv2.cvtColor(area,cv2.COLOR_RGB2HSV)[:,:,1]
    return round(float(np.median(sat))/255,5)


def report(root):
    rows=[]
    cv2.setNumThreads(1)
    for path in ("replay/glass","optics/glass-orbit","polish/glass-orbit","polish/glass-arc","polish/glass-arc-hd"):
        src=root/("rig2-"+path+".mp4")
        source=shot(src)
        if rows:
            validate([rows[0]["input"],source],())
        values=[]
        with av.open(str(src)) as video:
            stream,=video.streams.video
            stream.codec_context.thread_count=2
            assert stream.average_rate==24
            for i,frame in enumerate(video.decode(video=0)):
                assert i==frame.pts*frame.time_base*24
                values.append(color(frame.to_ndarray(format="rgb24")))
        assert len(values)==121
        rows.append(dict(input=source,values=values,opening=float(np.median(values[:24])),
                         end=float(np.median(values[96:120])),last=values[120]))
    return dict(note="Exploratory fixed box selected after viewing. x 45–55%, y 68–84% of the 16:9 aperture. Median HSV saturation, then medians over frames 0–23 and 96–119. Reflections, framing and visible background can change saturation. This is neither a liquid mask nor a physics or aesthetic score.",takes=rows)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("root",type=Path)
    p.add_argument("target",type=Path)
    args=p.parse_args()
    result=report(args.root)
    args.target.write_text(json.dumps(result,indent=2,allow_nan=False)+"\n")
    for r in result["takes"]:
        print(r["input"]["file"],r["opening"],r["end"],r["last"])
