"""Private persistent-highlight probe for the high-contrast yacht in a daylight aerial."""
from pathlib import Path
import cv2
import av
import numpy as np


def objects(gray):
    """Shortlist compact bright objects surrounded by much darker water."""
    count,masks,stats,centres=cv2.connectedComponentsWithStats((gray>170).astype(np.uint8))
    height,width=gray.shape
    out=[]
    for i in range(1,count):
        x,y,w,h,area=map(int,stats[i])
        if not 60<=area<=1600 or max(w,h)>75 or min(w,h)<5:
            continue
        if not 12<=x<=width-w-12 or not 12<=y<=height-h-12:
            continue
        halo=gray[y-10:y+h+10,x-10:x+w+10]
        if np.percentile(halo,65)>97:
            continue
        cx,cy=centres[i].tolist()
        out.append((round(cx,2),round(cy,2),area,w,h))
    return out


def track(candidates,point):
    """Stop at a missing observation rather than following the neighbouring vessel."""
    current=point
    trace=[]
    for frame in candidates:
        def distance(c):
            return float(np.hypot(current[0]-c[0],current[1]-c[1]))
        match=min(frame,key=distance,default=None)
        if not match or distance(match)>12 or (trace and not .36<=match[2]/trace[0][2]<=2.0):
            break
        trace.append(match)
        current=match
    return trace


def observations(path):
    cv2.setNumThreads(1)
    records=[]
    with av.open(str(path)) as clip:
        v=clip.streams.video[0]
        v.codec_context.thread_count=2
        for i,pic in enumerate(clip.decode(video=0)):
            if pic.pts*pic.time_base*24!=i or pic.width!=1920 or pic.height not in (1080,1088):
                raise ValueError("Check clock and framing")
            y=pic.to_ndarray(format="yuv420p")[:pic.height]
            if pic.height==1088:
                y=y[4:-4]
            records.append(objects(cv2.resize(y,(960,540),interpolation=cv2.INTER_AREA)))
        if len(records)!=v.frames or len(records)<120:
            raise ValueError("Check decoded length")
    return records


def primary(records):
    # The initial candidate is chosen without specifying shot coordinates.
    anchor=max(records[0],key=lambda r:r[2],default=None)
    if not anchor:
        return []
    return track(records,anchor)


if __name__=="__main__":
    import sys,json
    for name in sys.argv[1:]:
        data=observations(Path(name))
        trace=primary(data)
        print(Path(name).parent.name,len(trace),data[0],trace[-1:],flush=True)
